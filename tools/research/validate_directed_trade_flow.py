#!/usr/bin/env python3
"""Validate directed reachability in a THERIAN trade-network draft.

Interpretation for this diagnostic only: from_node_id -> to_node_id is a
directed trade-flow edge. Only active edges with approved endpoints and routes
are traversable. Reachability does not prove stock, contracts, travel access,
capacity, reservation, or delivery.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def _edge_disjoint_resilience(nodes, edges, source, target):
    """Unit-capacity directed max-flow; independence is by trade-edge ID only."""
    if source == target:
        return {
            "edge_disjoint_path_count": 0,
            "minimum_cut_edge_ids": [],
            "shared_route_refs_in_minimum_cut": [],
        }
    residual = {node: [] for node in nodes}
    originals = []
    for start, end, edge_id, refs in edges:
        fi, ri = len(residual[start]), len(residual[end])
        residual[start].append([end, ri, 1, edge_id, True])
        residual[end].append([start, fi, 0, edge_id, False])
        originals.append((start, end, edge_id, refs))
    flow = 0
    while True:
        parent = {source: None}
        queue = [source]
        for current in queue:
            for index, arc in enumerate(residual[current]):
                neighbor, reverse, capacity, edge_id, original = arc
                if capacity > 0 and neighbor not in parent:
                    parent[neighbor] = (current, index)
                    queue.append(neighbor)
                    if neighbor == target:
                        break
            if target in parent:
                break
        if target not in parent:
            break
        cursor = target
        while parent[cursor] is not None:
            previous, index = parent[cursor]
            arc = residual[previous][index]
            arc[2] -= 1
            residual[cursor][arc[1]][2] += 1
            cursor = previous
        flow += 1
    reachable = {source}
    queue = [source]
    for current in queue:
        for neighbor, reverse, capacity, edge_id, original in residual[current]:
            if capacity > 0 and neighbor not in reachable:
                reachable.add(neighbor)
                queue.append(neighbor)
    cut = [item for item in originals if item[0] in reachable and item[1] not in reachable]
    usage = {}
    for start, end, edge_id, refs in cut:
        for ref in set(refs):
            usage[ref] = usage.get(ref, 0) + 1
    shared_refs = sorted(ref for ref, count in usage.items() if count > 1)
    return {
        "edge_disjoint_path_count": flow,
        "minimum_cut_edge_ids": sorted(item[2] for item in cut),
        "shared_route_refs_in_minimum_cut": shared_refs,
        "edge_disjoint_path_scope": "trade_edge_ids_only",
        "physical_route_independence_proven": False,
        "shared_route_dependency_detected": bool(shared_refs),
    }

def analyze(data: Any = None, source_id: str | None = None,
            target_id: str | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "errors": [], "warnings": [], "active_directed_edge_count": 0,
        "reachable_from_source": [], "path": None, "target_reachable": None,
        "edge_disjoint_path_count": None, "minimum_cut_edge_ids": [],
        "shared_route_refs_in_minimum_cut": [],
        "edge_disjoint_path_scope": "trade_edge_ids_only",
        "physical_route_independence_proven": False,
        "shared_route_dependency_detected": False,
    }
    if data is None:
        result["warnings"].append("trade network not supplied; directed flow was not evaluated")
        return result
    if not isinstance(data, dict):
        result["errors"].append("root: expected an object")
        return result

    nodes_raw, routes_raw, edges_raw = (data.get("nodes"), data.get("routes"), data.get("edges"))
    for name, value in (("nodes", nodes_raw), ("routes", routes_raw), ("edges", edges_raw)):
        if not isinstance(value, list):
            result["errors"].append(f"{name}: expected an array")
    nodes: dict[str, dict[str, Any]] = {}
    routes: dict[str, dict[str, Any]] = {}
    for label, raw, dest in (("nodes", nodes_raw, nodes), ("routes", routes_raw, routes)):
        if not isinstance(raw, list):
            continue
        for i, item in enumerate(raw):
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
                result["errors"].append(f"{label}[{i}]: expected object with non-empty id")
                continue
            if item["id"] in dest:
                result["errors"].append(f"{label}[{i}]: duplicate id {item['id']!r}")
                continue
            dest[item["id"]] = item

    adjacency: dict[str, list[tuple[str, str]]] = {node_id: [] for node_id in nodes}
    seen_edges: set[str] = set()
    accepted_edges: list[tuple[str, str, str, list[str]]] = []
    edges = edges_raw if isinstance(edges_raw, list) else []
    allowed_statuses = {"proposed", "active", "restricted", "suspended", "retired"}
    for i, edge in enumerate(edges):
        if not isinstance(edge, dict):
            result["errors"].append(f"edges[{i}]: expected object")
            continue
        edge_id = edge.get("id")
        start, end, refs = edge.get("from_node_id"), edge.get("to_node_id"), edge.get("route_refs")
        valid = True
        if not isinstance(edge_id, str) or not edge_id:
            edge_id = f"<edges[{i}]>"
            result["errors"].append(f"edges[{i}]: missing non-empty id")
            valid = False
        elif edge_id in seen_edges:
            result["errors"].append(f"edges[{i}]: duplicate edge id {edge_id!r}")
            valid = False
        else:
            seen_edges.add(edge_id)
        if not isinstance(start, str) or start not in nodes:
            result["errors"].append(f"edge {edge_id}: unknown from_node_id {start!r}")
            valid = False
        if not isinstance(end, str) or end not in nodes:
            result["errors"].append(f"edge {edge_id}: unknown to_node_id {end!r}")
            valid = False
        if isinstance(start, str) and start == end:
            result["errors"].append(f"edge {edge_id}: self-loop is not a valid trade flow")
            valid = False
        status = edge.get("status")
        if not isinstance(status, str) or status not in allowed_statuses:
            result["errors"].append(f"edge {edge_id}: unknown edge status {status!r}")
            valid = False
        if not isinstance(refs, list) or not refs:
            result["errors"].append(f"edge {edge_id}: route_refs must be a non-empty array")
            valid = False
        else:
            for ref in refs:
                if not isinstance(ref, str) or ref not in routes:
                    result["errors"].append(f"edge {edge_id}: unknown route_ref {ref!r}")
                    valid = False
        if not valid or status != "active":
            continue
        if nodes[start].get("status") != "approved":
            result["errors"].append(f"edge {edge_id}: active source {start} is not approved")
            continue
        if nodes[end].get("status") != "approved":
            result["errors"].append(f"edge {edge_id}: active destination {end} is not approved")
            continue
        unapproved = [ref for ref in refs if routes[ref].get("status") != "approved"]
        if unapproved:
            result["errors"].append(f"edge {edge_id}: active route(s) not approved: {', '.join(unapproved)}")
            continue
        adjacency[start].append((end, edge_id))
        accepted_edges.append((start, end, edge_id, list(refs)))
        result["active_directed_edge_count"] += 1

    for values in adjacency.values():
        values.sort(key=lambda item: (item[0], item[1]))

    if source_id is not None:
        if not isinstance(source_id, str):
            result["errors"].append(f"source_id must be a string, got {type(source_id).__name__}")
        elif source_id not in nodes:
            result["errors"].append(f"source node {source_id!r} does not exist")
        else:
            parent: dict[str, tuple[str, str] | None] = {source_id: None}
            queue = [source_id]
            for current in queue:
                for neighbor, edge_id in adjacency[current]:
                    if neighbor not in parent:
                        parent[neighbor] = (current, edge_id)
                        queue.append(neighbor)
            result["reachable_from_source"] = sorted(parent)
            if target_id is not None:
                if not isinstance(target_id, str):
                    result["errors"].append(f"target_id must be a string, got {type(target_id).__name__}")
                    result["target_reachable"] = False
                elif target_id not in nodes:
                    result["errors"].append(f"target node {target_id!r} does not exist")
                    result["target_reachable"] = False
                else:
                    result["target_reachable"] = target_id in parent
                    if target_id in parent:
                        path_nodes = [target_id]
                        path_edges: list[str] = []
                        cursor = target_id
                        while parent[cursor] is not None:
                            previous, edge_id = parent[cursor]  # type: ignore[misc]
                            path_edges.append(edge_id)
                            path_nodes.append(previous)
                            cursor = previous
                        result["path"] = {"nodes": list(reversed(path_nodes)),
                                          "edges": list(reversed(path_edges))}
                    result.update(_edge_disjoint_resilience(sorted(nodes), accepted_edges, source_id, target_id))
                    if result["shared_route_refs_in_minimum_cut"]:
                        result["warnings"].append(
                            "minimum cut contains multiple trade edges sharing physical route refs; "
                            "edge-disjoint trade paths do not prove independent physical routes"
                        )
    elif target_id is not None:
        result["errors"].append("target_id requires source_id")
    else:
        result["warnings"].append("source_id not supplied; no directed reachability query was run")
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
