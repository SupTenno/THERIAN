#!/usr/bin/env python3
"""Diagnose connectivity and single-point failures in a THERIAN trade draft.

Only edges with status=active participate in the operational graph. This is an
undirected reachability diagnostic; it does not model direction, capacity,
prices, travel time, or shipment flow. Geographic bridge features are unrelated
to graph-theoretic bridge edges reported here.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def analyze(data: Any = None) -> dict[str, Any]:
    if data is None:
        return {"warnings": ["trade network not supplied; connectivity was not evaluated"],
                "errors": [], "components": [], "isolated_nodes": [], "dead_ends": [],
                "critical_edges": [], "articulation_nodes": [], "invalid_edges": [],
                "node_failure_components": {}}
    if not isinstance(data, dict):
        return {"warnings": [], "errors": ["root: expected an object"], "components": [],
                "isolated_nodes": [], "dead_ends": [], "critical_edges": [],
                "articulation_nodes": [], "invalid_edges": [], "node_failure_components": {}}

    warnings: list[str] = []
    errors: list[str] = []
    raw_nodes, raw_routes, raw_edges = data.get("nodes"), data.get("routes"), data.get("edges")
    for key, value in (("nodes", raw_nodes), ("routes", raw_routes), ("edges", raw_edges)):
        if not isinstance(value, list):
            errors.append(f"{key}: expected an array")
    nodes_list = raw_nodes if isinstance(raw_nodes, list) else []
    routes_list = raw_routes if isinstance(raw_routes, list) else []
    edges_list = raw_edges if isinstance(raw_edges, list) else []

    nodes: dict[str, dict[str, Any]] = {}
    for i, item in enumerate(nodes_list):
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
            errors.append(f"nodes[{i}]: expected object with non-empty id")
            continue
        if item["id"] in nodes:
            errors.append(f"nodes[{i}]: duplicate node id {item['id']!r}")
            continue
        nodes[item["id"]] = item

    routes: dict[str, dict[str, Any]] = {}
    for i, item in enumerate(routes_list):
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
            errors.append(f"routes[{i}]: expected object with non-empty id")
            continue
        if item["id"] in routes:
            errors.append(f"routes[{i}]: duplicate route id {item['id']!r}")
            continue
        routes[item["id"]] = item

    adjacency: dict[str, list[tuple[str, str]]] = {node_id: [] for node_id in nodes}
    invalid_edges: list[str] = []
    active_edge_ids: set[str] = set()
    seen_edge_ids: set[str] = set()
    for i, edge in enumerate(edges_list):
        if not isinstance(edge, dict):
            errors.append(f"edges[{i}]: expected object")
            continue
        edge_id = edge.get("id")
        start, end = edge.get("from_node_id"), edge.get("to_node_id")
        refs = edge.get("route_refs")
        valid = True
        if not isinstance(edge_id, str) or not edge_id:
            errors.append(f"edges[{i}]: missing non-empty id")
            valid = False
            edge_id = f"<edges[{i}]>"
        elif edge_id in seen_edge_ids:
            errors.append(f"edges[{i}]: duplicate edge id {edge_id!r}")
            valid = False
        else:
            seen_edge_ids.add(edge_id)
        if not isinstance(start, str) or start not in nodes:
            errors.append(f"edge {edge_id}: unknown from_node_id {start!r}")
            valid = False
        if not isinstance(end, str) or end not in nodes:
            errors.append(f"edge {edge_id}: unknown to_node_id {end!r}")
            valid = False
        if isinstance(start, str) and start == end:
            errors.append(f"edge {edge_id}: self-loop is not a valid trade connection")
            valid = False
        edge_status = edge.get("status")
        if not isinstance(edge_status, str) or edge_status not in {"proposed", "active", "restricted", "suspended", "retired"}:
            errors.append(f"edge {edge_id}: unknown edge status {edge.get('status')!r}")
            valid = False
        if not isinstance(refs, list) or not refs:
            errors.append(f"edge {edge_id}: route_refs must be a non-empty array")
            valid = False
        else:
            for ref in refs:
                if not isinstance(ref, str) or ref not in routes:
                    errors.append(f"edge {edge_id}: unknown route_ref {ref!r}")
                    valid = False
        if not valid:
            invalid_edges.append(edge_id)
            continue
        if edge.get("status") != "active":
            continue
        # Keep the existing approval gate: an operational edge must connect
        # approved nodes over approved routes.
        if nodes[start].get("status") != "approved":
            errors.append(f"edge {edge_id}: active endpoint {start} is not approved")
            invalid_edges.append(edge_id)
            continue
        if nodes[end].get("status") != "approved":
            errors.append(f"edge {edge_id}: active endpoint {end} is not approved")
            invalid_edges.append(edge_id)
            continue
        unapproved = [ref for ref in refs if routes[ref].get("status") != "approved"]
        if unapproved:
            errors.append(f"edge {edge_id}: active route(s) not approved: {', '.join(unapproved)}")
            invalid_edges.append(edge_id)
            continue
        active_edge_ids.add(edge_id)
        adjacency[start].append((end, edge_id))
        adjacency[end].append((start, edge_id))

    # Tarjan DFS handles parallel edges by tracking the parent edge ID.
    discovery: dict[str, int] = {}
    low: dict[str, int] = {}
    bridges: set[str] = set()
    articulation: set[str] = set()
    clock = 0

    def visit(node: str, parent_edge: str | None) -> None:
        nonlocal clock
        clock += 1
        discovery[node] = low[node] = clock
        children = 0
        for neighbor, edge_id in adjacency[node]:
            if edge_id == parent_edge:
                continue
            if neighbor not in discovery:
                children += 1
                visit(neighbor, edge_id)
                low[node] = min(low[node], low[neighbor])
                if low[neighbor] > discovery[node]:
                    bridges.add(edge_id)
                if parent_edge is not None and low[neighbor] >= discovery[node]:
                    articulation.add(node)
            else:
                low[node] = min(low[node], discovery[neighbor])
        if parent_edge is None and children > 1:
            articulation.add(node)

    for node_id in nodes:
        if node_id not in discovery:
            visit(node_id, None)

    def components(excluded_node: str | None = None, excluded_edge: str | None = None) -> list[list[str]]:
        seen: set[str] = set()
        result: list[list[str]] = []
        for start in sorted(nodes):
            if start == excluded_node or start in seen:
                continue
            stack = [start]
            seen.add(start)
            group: list[str] = []
            while stack:
                current = stack.pop()
                group.append(current)
                for neighbor, edge_id in adjacency[current]:
                    if edge_id == excluded_edge or neighbor == excluded_node or neighbor in seen:
                        continue
                    seen.add(neighbor)
                    stack.append(neighbor)
            result.append(sorted(group))
        return result

    groups = components()
    degrees = {node_id: len(adjacency[node_id]) for node_id in nodes}
    isolated = sorted(node_id for node_id, degree in degrees.items() if degree == 0)
    dead_ends = sorted(node_id for node_id, degree in degrees.items() if degree == 1)
    # Degree-one nodes are diagnostic only: a port, village, or terminal stop
    # may intentionally be a leaf in the network.
    if dead_ends:
        warnings.append("degree-1 nodes are terminal candidates, not automatic errors: " + ", ".join(dead_ends))
    failure_components = {
        node_id: components(excluded_node=node_id)
        for node_id in sorted(nodes) if len(components(excluded_node=node_id)) > len(groups)
    }
    return {
        "warnings": warnings,
        "errors": errors,
        "components": groups,
        "isolated_nodes": isolated,
        "dead_ends": dead_ends,
        "critical_edges": sorted(bridges),
        "articulation_nodes": sorted(articulation),
        "invalid_edges": sorted(set(invalid_edges)),
        "node_failure_components": failure_components,
        "active_edge_count": len(active_edge_ids),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trade_network", nargs="?", help="trade-network draft JSON")
    args = parser.parse_args()
    if not args.trade_network:
        result = analyze()
    else:
        try:
            result = analyze(json.loads(Path(args.trade_network).read_text(encoding="utf-8")))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            print(f"cannot read trade network: {exc}", file=sys.stderr)
            return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
