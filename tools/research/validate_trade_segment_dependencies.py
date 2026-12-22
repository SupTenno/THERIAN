#!/usr/bin/env python3
"""Diagnose directed trade reachability under RouteSegment failures.

Each active TradeEdge declares the physical RouteSegment IDs it depends on.
This checks single-segment outages against the directed trade graph. It does
not prove geometry continuity, travel direction, capacity, or delivery.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


def analyze(data: Any = None, source_id: str | None = None,
            target_id: str | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "errors": [], "warnings": [], "segment_level_evaluated": False,
        "active_trade_edge_count": 0, "reachable_from_source": [],
        "target_reachable": None, "path": None, "critical_segments": [],
        "segment_failure_reachability": {}, "shared_segment_dependencies": {},
        "junction_geometry_evaluated": False, "junction_coordinate_mismatches": [],
        "cross_segment_intersections": [],
    }
    if data is None:
        result["warnings"].append("trade network not supplied; segment failures were not evaluated")
        return result
    if not isinstance(data, dict):
        result["errors"].append("root: expected an object")
        return result

    raw_nodes, raw_segments, raw_edges = data.get("nodes"), data.get("route_segments"), data.get("edges")
    raw_junctions = data.get("route_junctions")
    for name, value in (("nodes", raw_nodes), ("route_segments", raw_segments), ("edges", raw_edges)):
        if not isinstance(value, list):
            result["errors"].append(f"{name}: expected an array")
    if not isinstance(raw_segments, list):
        result["warnings"].append("segment-level resilience unavailable without route_segments registry")
        return result

    def index_records(label: str, raw: Any) -> dict[str, dict[str, Any]]:
        indexed: dict[str, dict[str, Any]] = {}
        if not isinstance(raw, list):
            return indexed
        for i, item in enumerate(raw):
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
                result["errors"].append(f"{label}[{i}]: expected object with non-empty id")
                continue
            if item["id"] in indexed:
                result["errors"].append(f"{label}[{i}]: duplicate id {item['id']!r}")
                continue
            indexed[item["id"]] = item
        return indexed

    nodes = index_records("nodes", raw_nodes)
    segments = index_records("route_segments", raw_segments)
    junctions = index_records("route_junctions", raw_junctions) if isinstance(raw_junctions, list) else {}
    if raw_junctions is not None and not isinstance(raw_junctions, list):
        result["errors"].append("route_junctions: expected an array")
    if not isinstance(raw_junctions, list):
        result["warnings"].append("junction coordinate validation unavailable without route_junctions registry")

    def local_point(value: Any) -> tuple[float, float] | None:
        if not isinstance(value, dict):
            return None
        x, z = value.get("x"), value.get("z")
        if (isinstance(x, bool) or not isinstance(x, (int, float)) or
            isinstance(z, bool) or not isinstance(z, (int, float)) or
            not math.isfinite(x) or not math.isfinite(z) or
            not 0 <= x <= 1200 or not 0 <= z <= 1200):
            return None
        return float(x), float(z)

    invalid_junctions: set[str] = set()
    for junction_id, junction in junctions.items():
        if junction.get("status") != "approved":
            result["errors"].append(f"route junction {junction_id}: status must be approved for active trade use")
            invalid_junctions.add(junction_id)
        if local_point(junction.get("local_position")) is None:
            result["errors"].append(f"route junction {junction_id}: invalid local_position in LOCAL_XZ_1200")
            invalid_junctions.add(junction_id)

    def distance(a: tuple[float, float], b: tuple[float, float]) -> float:
        return math.hypot(a[0] - b[0], a[1] - b[1])

    def orientation(a, b, c) -> float:
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    def on_segment(a, b, point, epsilon=1e-9) -> bool:
        return (min(a[0], b[0]) - epsilon <= point[0] <= max(a[0], b[0]) + epsilon and
                min(a[1], b[1]) - epsilon <= point[1] <= max(a[1], b[1]) + epsilon)

    def intersects(a, b, c, d) -> bool:
        o1, o2 = orientation(a, b, c), orientation(a, b, d)
        o3, o4 = orientation(c, d, a), orientation(c, d, b)
        eps = 1e-9
        if ((o1 > eps and o2 < -eps) or (o1 < -eps and o2 > eps)) and (
            (o3 > eps and o4 < -eps) or (o3 < -eps and o4 > eps)
        ):
            return True
        return ((abs(o1) <= eps and on_segment(a, b, c)) or
                (abs(o2) <= eps and on_segment(a, b, d)) or
                (abs(o3) <= eps and on_segment(c, d, a)) or
                (abs(o4) <= eps and on_segment(c, d, b)))

    coordinate_tolerance = data.get("junction_coordinate_tolerance", 1.0)
    if (isinstance(coordinate_tolerance, bool) or
        not isinstance(coordinate_tolerance, (int, float)) or
        not math.isfinite(coordinate_tolerance) or coordinate_tolerance < 0):
        result["errors"].append("junction_coordinate_tolerance: expected a finite non-negative number")
        coordinate_tolerance = 1.0
    invalid_segments: set[str] = set()
    segment_geometries: dict[str, list[tuple[float, float]]] = {}
    for segment_id, segment in segments.items():
        start_junction, end_junction = segment.get("from_junction_id"), segment.get("to_junction_id")
        if (start_junction is None) != (end_junction is None):
            result["errors"].append(f"route segment {segment_id}: both junction refs must be supplied together")
            invalid_segments.add(segment_id)
        elif start_junction is not None and (
            not isinstance(start_junction, str) or not start_junction or
            not isinstance(end_junction, str) or not end_junction or
            start_junction == end_junction
        ):
            result["errors"].append(f"route segment {segment_id}: invalid junction endpoints")
            invalid_segments.add(segment_id)
        if isinstance(raw_junctions, list) and start_junction is not None and end_junction is not None:
            if start_junction not in junctions or end_junction not in junctions:
                result["errors"].append(f"route segment {segment_id}: unknown route junction reference")
                invalid_segments.add(segment_id)
            elif start_junction in invalid_junctions or end_junction in invalid_junctions:
                invalid_segments.add(segment_id)
            else:
                coordinates = segment.get("coordinates")
                if (not isinstance(coordinates, list) or len(coordinates) < 2 or
                    any(local_point({"x": point[0], "z": point[1]}) is None
                        if isinstance(point, (list, tuple)) and len(point) == 2 else True
                        for point in coordinates)):
                    result["errors"].append(
                        f"route segment {segment_id}: coordinates must contain at least two LOCAL_XZ_1200 [x, z] points"
                    )
                    invalid_segments.add(segment_id)
                else:
                    points = [(float(point[0]), float(point[1])) for point in coordinates]
                    first, last = points[0], points[-1]
                    if any(distance(points[i], points[i + 1]) <= 1e-9 for i in range(len(points) - 1)):
                        result["errors"].append(f"route segment {segment_id}: consecutive duplicate coordinates create a zero-length segment")
                        invalid_segments.add(segment_id)
                    crossing = None
                    for i in range(len(points) - 1):
                        for j in range(i + 2, len(points) - 1):
                            if intersects(points[i], points[i + 1], points[j], points[j + 1]):
                                crossing = (i, j)
                                break
                        if crossing is not None:
                            break
                    if crossing is not None:
                        result["errors"].append(
                            f"route segment {segment_id}: self-intersection between line parts {crossing[0]} and {crossing[1]}"
                        )
                        invalid_segments.add(segment_id)
                    segment_geometries[segment_id] = points
                    start_pos = local_point(junctions[start_junction].get("local_position"))
                    end_pos = local_point(junctions[end_junction].get("local_position"))
                    if start_pos is None or end_pos is None:
                        invalid_segments.add(segment_id)
                    elif distance(first, start_pos) > coordinate_tolerance:
                        result["errors"].append(
                            f"route segment {segment_id}: geometry start does not match junction {start_junction}"
                        )
                        invalid_segments.add(segment_id)
                    elif distance(last, end_pos) > coordinate_tolerance:
                        result["errors"].append(
                            f"route segment {segment_id}: geometry end does not match junction {end_junction}"
                        )
                        invalid_segments.add(segment_id)
    if isinstance(raw_junctions, list):
        result["junction_geometry_evaluated"] = True

    # A geometric crossing is not a graph connection. It is accepted only when
    # the two segments meet at the same explicitly shared endpoint junction.
    geometry_ids = sorted(segment_geometries)
    for left_index, left_id in enumerate(geometry_ids):
        left_segment = segments[left_id]
        left_points = segment_geometries[left_id]
        for right_id in geometry_ids[left_index + 1:]:
            right_segment = segments[right_id]
            right_points = segment_geometries[right_id]
            shared_junctions = {
                left_segment.get("from_junction_id"), left_segment.get("to_junction_id")
            } & {
                right_segment.get("from_junction_id"), right_segment.get("to_junction_id")
            }
            for i in range(len(left_points) - 1):
                for j in range(len(right_points) - 1):
                    if not intersects(left_points[i], left_points[i + 1], right_points[j], right_points[j + 1]):
                        continue
                    shared_endpoint = False
                    for junction_id in shared_junctions:
                        junction_position = local_point(junctions[junction_id].get("local_position"))
                        if junction_position is None:
                            continue
                        left_ends = (left_points[i], left_points[i + 1])
                        right_ends = (right_points[j], right_points[j + 1])
                        touches_at_same_endpoint = any(
                            distance(left_end, junction_position) <= coordinate_tolerance and
                            distance(right_end, junction_position) <= coordinate_tolerance and
                            distance(left_end, right_end) <= 1e-9
                            for left_end in left_ends for right_end in right_ends
                        )
                        collinear = (
                            abs(orientation(left_ends[0], left_ends[1], right_ends[0])) <= 1e-9 and
                            abs(orientation(left_ends[0], left_ends[1], right_ends[1])) <= 1e-9
                        )
                        overlap_length = 0.0
                        if collinear:
                            axis = 0 if abs(left_ends[0][0] - left_ends[1][0]) >= abs(left_ends[0][1] - left_ends[1][1]) else 1
                            overlap_length = min(max(left_ends[0][axis], left_ends[1][axis]),
                                                 max(right_ends[0][axis], right_ends[1][axis])) - max(
                                                     min(left_ends[0][axis], left_ends[1][axis]),
                                                     min(right_ends[0][axis], right_ends[1][axis]))
                        if touches_at_same_endpoint and overlap_length <= 1e-9:
                            shared_endpoint = True
                            break
                    if not shared_endpoint:
                        crossing = {
                            "left_segment_id": left_id,
                            "right_segment_id": right_id,
                            "left_part_index": i,
                            "right_part_index": j,
                        }
                        result["cross_segment_intersections"].append(crossing)
                        invalid_segments.add(left_id)
                        invalid_segments.add(right_id)
                        break
                if any(item["left_segment_id"] == left_id and item["right_segment_id"] == right_id
                       for item in result["cross_segment_intersections"]):
                    break
    for item in result["cross_segment_intersections"]:
        result["errors"].append(
            "route segments intersect without a shared endpoint junction: "
            f"{item['left_segment_id']} / {item['right_segment_id']}"
        )

    edges = raw_edges if isinstance(raw_edges, list) else []
    adjacency: dict[str, list[tuple[str, str]]] = {node_id: [] for node_id in nodes}
    accepted: dict[str, dict[str, Any]] = {}
    seen_edge_ids: set[str] = set()
    segment_users: dict[str, list[str]] = {segment_id: [] for segment_id in segments}
    allowed_statuses = {"proposed", "active", "restricted", "suspended", "retired"}

    for i, edge in enumerate(edges):
        if not isinstance(edge, dict):
            result["errors"].append(f"edges[{i}]: expected object")
            continue
        edge_id = edge.get("id")
        start, end, refs = edge.get("from_node_id"), edge.get("to_node_id"), edge.get("route_segment_refs")
        valid = True
        if not isinstance(edge_id, str) or not edge_id:
            result["errors"].append(f"edges[{i}]: missing non-empty id")
            valid = False
            edge_id = f"<edges[{i}]>"
        elif edge_id in seen_edge_ids:
            result["errors"].append(f"edges[{i}]: duplicate edge id {edge_id!r}")
            valid = False
        else:
            seen_edge_ids.add(edge_id)
        if not isinstance(start, str) or start not in nodes:
            result["errors"].append(f"edge {edge_id}: unknown from_node_id {start!r}")
            valid = False
        if not isinstance(end, str) or end not in nodes:
            result["errors"].append(f"edge {edge_id}: unknown to_node_id {end!r}")
            valid = False
        if isinstance(start, str) and start == end:
            result["errors"].append(f"edge {edge_id}: self-loop is invalid")
            valid = False
        status = edge.get("status")
        if not isinstance(status, str) or status not in allowed_statuses:
            result["errors"].append(f"edge {edge_id}: unknown edge status {status!r}")
            valid = False
        if not valid or status != "active":
            continue
        if not isinstance(refs, list) or not refs or any(not isinstance(ref, str) or not ref for ref in refs):
            result["errors"].append(f"edge {edge_id}: active edge requires non-empty route_segment_refs")
            continue
        if len(set(refs)) != len(refs):
            result["errors"].append(f"edge {edge_id}: duplicate route_segment_refs are not allowed")
            continue
        for ref in refs:
            if ref not in segments:
                result["errors"].append(f"edge {edge_id}: unknown route_segment_ref {ref!r}")
                valid = False
            elif segments[ref].get("status") != "approved":
                result["errors"].append(f"edge {edge_id}: route segment {ref!r} is not approved")
                valid = False
        if not valid:
            continue
        if nodes[start].get("status") != "approved" or nodes[end].get("status") != "approved":
            result["errors"].append(f"edge {edge_id}: active endpoints must be approved")
            continue
        ordered_segments = [segments[ref] for ref in refs]
        if any(ref in invalid_segments for ref in refs):
            result["errors"].append(f"edge {edge_id}: one or more route segments have invalid junction geometry")
            continue
        node_junctions = (nodes[start].get("junction_id"), nodes[end].get("junction_id"))
        segment_junctions_complete = all(
            isinstance(segment.get("from_junction_id"), str) and segment.get("from_junction_id") and
            isinstance(segment.get("to_junction_id"), str) and segment.get("to_junction_id")
            for segment in ordered_segments
        )
        if segment_junctions_complete:
            for endpoint_name, node_id, node_junction, route_junction in (
                ("start", start, node_junctions[0], ordered_segments[0]["from_junction_id"]),
                ("end", end, node_junctions[1], ordered_segments[-1]["to_junction_id"]),
            ):
                if node_junction is None:
                    result["warnings"].append(
                        f"edge {edge_id}: {endpoint_name} endpoint-to-node junction match not evaluated; node junction_id is missing"
                    )
                elif not isinstance(node_junction, str) or not node_junction:
                    result["errors"].append(f"edge {edge_id}: node {node_id} junction_id must be a non-empty string")
                    valid = False
                elif route_junction != node_junction:
                    if endpoint_name == "start":
                        result["errors"].append(
                            f"edge {edge_id}: route start junction does not match source node {node_id}"
                        )
                    else:
                        result["errors"].append(
                            f"edge {edge_id}: route end junction does not match destination node {node_id}"
                        )
                    valid = False
        else:
            result["warnings"].append(
                f"edge {edge_id}: endpoint-to-node junction match not evaluated; route segment junction refs are incomplete"
            )
        if isinstance(raw_junctions, list) and segment_junctions_complete:
            for node_id, junction_id in zip((start, end), node_junctions):
                if junction_id is None:
                    continue
                if junction_id not in junctions:
                    result["errors"].append(f"edge {edge_id}: node {node_id} references unknown junction {junction_id!r}")
                    valid = False
                    continue
                node_pos = local_point(nodes[node_id].get("local_position"))
                junction_pos = local_point(junctions[junction_id].get("local_position"))
                if node_pos is not None and junction_pos is not None and distance(node_pos, junction_pos) > coordinate_tolerance:
                    result["errors"].append(f"edge {edge_id}: node {node_id} position does not match junction {junction_id}")
                    valid = False
                elif node_pos is None:
                    result["warnings"].append(f"edge {edge_id}: node {node_id} has no valid local_position; settlement-to-junction coordinates not evaluated")
        if all("from_junction_id" in segment and "to_junction_id" in segment
               for segment in ordered_segments):
            for previous, current in zip(ordered_segments, ordered_segments[1:]):
                if previous["to_junction_id"] != current["from_junction_id"]:
                    result["errors"].append(
                        f"edge {edge_id}: discontinuous route segment chain "
                        f"{previous['id']} -> {current['id']}"
                    )
                    valid = False
                    break
        else:
            result["warnings"].append(
                f"edge {edge_id}: junction continuity not evaluated; segment endpoint refs are incomplete"
            )
        if not valid:
            continue
        accepted[edge_id] = {"start": start, "end": end, "segments": set(refs)}
        adjacency[start].append((end, edge_id))
        for ref in refs:
            segment_users[ref].append(edge_id)

    result["segment_level_evaluated"] = True
    result["active_trade_edge_count"] = len(accepted)
    for values in adjacency.values():
        values.sort(key=lambda item: (item[0], item[1]))

    result["shared_segment_dependencies"] = {
        segment_id: sorted(users) for segment_id, users in sorted(segment_users.items()) if len(users) > 1
    }

    if source_id is None:
        if target_id is not None:
            result["errors"].append("target_id requires source_id")
        else:
            result["warnings"].append("source_id not supplied; no segment failure query was run")
        return result
    if not isinstance(source_id, str) or source_id not in nodes:
        result["errors"].append(f"unknown source node {source_id!r}")
        return result

    def reachable(excluded_segment: str | None = None) -> set[str]:
        seen = {source_id}
        queue = [source_id]
        for current in queue:
            for neighbor, edge_id in adjacency[current]:
                if excluded_segment is not None and excluded_segment in accepted[edge_id]["segments"]:
                    continue
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append(neighbor)
        return seen

    base = reachable()
    result["reachable_from_source"] = sorted(base)
    if target_id is None:
        return result
    if not isinstance(target_id, str) or target_id not in nodes:
        result["errors"].append(f"unknown target node {target_id!r}")
        result["target_reachable"] = False
        return result

    result["target_reachable"] = target_id in base
    if target_id in base:
        parent: dict[str, tuple[str, str] | None] = {source_id: None}
        queue = [source_id]
        for current in queue:
            for neighbor, edge_id in adjacency[current]:
                if neighbor not in parent:
                    parent[neighbor] = (current, edge_id)
                    queue.append(neighbor)
        path_nodes, path_edges = [target_id], []
        cursor = target_id
        while parent[cursor] is not None:
            previous, edge_id = parent[cursor]
            path_edges.append(edge_id)
            path_nodes.append(previous)
            cursor = previous
        result["path"] = {"nodes": list(reversed(path_nodes)), "edges": list(reversed(path_edges))}

    for segment_id in sorted(segments):
        remains_reachable = target_id in reachable(segment_id)
        result["segment_failure_reachability"][segment_id] = remains_reachable
        if result["target_reachable"] and not remains_reachable:
            result["critical_segments"].append(segment_id)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trade_network", help="trade-network draft JSON")
    parser.add_argument("--source", dest="source_id")
    parser.add_argument("--target", dest="target_id")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.trade_network).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"cannot read trade network: {exc}", file=sys.stderr)
        return 2
    result = analyze(data, args.source_id, args.target_id)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
