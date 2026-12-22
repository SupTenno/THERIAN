#!/usr/bin/env python3
"""Diagnose trade-edge reachability under physical RouteSegment failures.

This draft diagnostic treats each edge's route_segment_refs as a set of
physical dependencies. It does not validate geometric continuity, travel
direction, capacity, or whether a shipment is actually deliverable.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def analyze(data: Any = None, source_id: str | None = None,
            target_id: str | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "errors": [], "warnings": [], "segment_level_evaluated": False,
        "active_trade_edge_count": 0, "reachable_from_source": [],
        "target_reachable": None, "path": None,
        "critical_segments": [], "segment_failure_reachability": {},
        "shared_segment_dependencies": {},
    }
    if data is None:
        result["warnings"].append("trade network not supplied; segment failures were not evaluated")
        return result
    if not isinstance(data, dict):
        result["errors"].append("root: expected an object")
        return result

    raw_nodes, raw_segments, raw_edges = data.get("nodes"), data.get("route_segments"), data.get("edges")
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
    edges = raw_edges if isinstance(raw_edges, list) else []
    adjacency: dict[str, list[tuple[str, str]]] = {node_id: [] for node_id in nodes}
    accepted: dict[str, dict[str, Any]] = {}
    segment_users: dict[str, list[str]] = {segment_id: [] for segment_id in segments}

    for i, edge in enumerate(edges):
        if not isinstance(edge, dict):
            result["errors"].append(f"edges[{i}]: expected object")
            continue
        edge_id = edge.get("id")
        start, end = edge.get("from_node_id"), edge.get("to_node_id")
        refs = edge.get("route_segment_refs")
        valid = True
        if not isinstance(edge_id, str) or not edge_id:
            result["errors"].append(f"edges[{i}]: missing non-empty id")
            valid = False
            edge_id = f"<edges[{i}]>"
        elif edge_id in accepted:
            result["errors"].append(f"edges[{i}]: duplicate edge id {edge_id!r}")
            valid = False
        if not isinstance(start, str) or start not in nodes:
            result["errors"].append(f"edge {edge_id}: unknown from_node_id {start!r}")
            valid = False
        if not isinstance(end, str) or end not in nodes:
            result["errors"].append(f"edge {edge_id}: unknown to_node_id {end!r}")
            valid = False
        if isinstance(start, str) and start == end:
            result["errors"].append(f"edge {edge_id}: self-loop is invalid")
            valid = False
        if edge.get("status") != "active":
            continue
        if not isinstance(refs, list) or not refs or any(not isinstance(ref, str) for ref in refs):
            result["errors"].append(f"edge {edge_id}: active edge requires non-empty route_segment_refs")
            valid = False
        else:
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
        accepted[edge_id] = {"start": start, "end": end, "segments": sorted(set(refs))}
        adjacency[start].append((end, edge_id))
        for ref in set(refs):
            segment_users[ref].append(edge_id)

    result["segment_level_evaluated"] = True
    result["active_trade_edge_count"] = len(accepted)
    for values in adjacency.values():
        values.sort(key=lambda item: (item[0], item[1]))

    def reachable(excluded_segment: str | None = None) -> set[str]:
        if source_id not in nodes:
            return set()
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

    result["shared_segment_dependencies"] = {
        segment_id: sorted(users) for segment_id, users in sorted(segment_users.items()) if len(users) > 1
    }

    if source_id is not None:
        if not isinstance(source_id, str) or source_id not in nodes:
            result["errors"].append(f"unknown source node {source_id!r}")
        else:
            base = reachable()
            result["reachable_from_source"] = sorted(base)
            if target_id is not None:
                if not isinstance(target_id, str) or target_id not in nodes:
                    result["errors"].append(f"unknown target node {target_id!r}")
                    result["target_reachable"] = False
                else:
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
                        result["path"] = {"nodes": list(reversed(path_nodes)),
                                          "edges": list(reversed(path_edges))}
                    for segment_id in sorted(segments):
                        after = reachable(segment_id)
                        result["segment_failure_reachability"][segment_id] = target_id in after
                        if target_id in base and target_id not in after:
                            result["critical_segments"].append(segment_id)
    elif target_id is not None:
        result["errors"].append("target_id requires source_id")
    else:
        result["warnings"].append("source_id not supplied; no segment failure query was run")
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
