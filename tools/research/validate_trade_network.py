#!/usr/bin/env python3
"""Validate draft THERIAN trade-network references and approval gates.

Uses only the Python standard library. This is a static data-contract validator,
not a runtime simulation or a substitute for travel/economy subsystem tests.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

VALID_CONFIDENCE = {"low", "medium", "high"}
VALID_NODE_STATUS = {"candidate", "draft", "checked", "approved", "inactive"}
VALID_ROUTE_STATUS = {"candidate", "draft", "checked", "approved", "blocked", "retired"}
VALID_EDGE_STATUS = {"proposed", "active", "restricted", "suspended", "retired"}


def _unique_index(items: list[dict[str, Any]], key: str, label: str, errors: list[str]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(items):
        identifier = item.get(key)
        if not isinstance(identifier, str) or not identifier.strip():
            errors.append(f"{label}[{index}]: missing non-empty {key}")
            continue
        if identifier in result:
            errors.append(f"{label}[{index}]: duplicate {key} {identifier!r}")
            continue
        result[identifier] = item
    return result


def validate_document(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["root: expected an object"]

    if data.get("schema_version") != 1:
        errors.append("schema_version: expected 1")
    if not isinstance(data.get("coordinate_system_id"), str) or not data["coordinate_system_id"].strip():
        errors.append("coordinate_system_id: expected a non-empty string")
    if data.get("status") not in {"draft", "checked", "approved"}:
        errors.append("status: expected draft, checked or approved")

    collections: dict[str, list[dict[str, Any]]] = {}
    for name in ("nodes", "routes", "edges"):
        value = data.get(name)
        if not isinstance(value, list):
            errors.append(f"{name}: expected an array")
            collections[name] = []
        else:
            collections[name] = [item for item in value if isinstance(item, dict)]
            if len(collections[name]) != len(value):
                errors.append(f"{name}: every item must be an object")

    nodes = _unique_index(collections["nodes"], "id", "nodes", errors)
    routes = _unique_index(collections["routes"], "id", "routes", errors)
    _unique_index(collections["edges"], "id", "edges", errors)

    for node_id, node in nodes.items():
        if node.get("status") not in VALID_NODE_STATUS:
            errors.append(f"node {node_id}: invalid status")
        source = node.get("source")
        if not isinstance(source, dict) or not isinstance(source.get("ref"), str) or not source["ref"].strip():
            errors.append(f"node {node_id}: source.ref is required")
        elif source.get("confidence") not in VALID_CONFIDENCE:
            errors.append(f"node {node_id}: source.confidence must be low, medium or high")
        if "local_position" in node and "game_position" in node:
            errors.append(f"node {node_id}: local_position and game_position cannot coexist before an explicit transform contract")
        local = node.get("local_position")
        if local is not None:
            if not isinstance(local, dict) or not all(isinstance(local.get(k), (int, float)) for k in ("x", "z")):
                errors.append(f"node {node_id}: local_position requires numeric x and z")
            elif not (0 <= local["x"] <= 1200 and 0 <= local["z"] <= 1200):
                errors.append(f"node {node_id}: local_position is outside LOCAL_XZ_1200 bounds")
        game = node.get("game_position")
        if game is not None and (not isinstance(game, dict) or not isinstance(game.get("world_id"), str) or not game["world_id"].strip() or type(game.get("x")) is not int or type(game.get("z")) is not int):
            errors.append(f"node {node_id}: game_position requires world_id and integer x/z")

    for route_id, route in routes.items():
        if route.get("status") not in VALID_ROUTE_STATUS:
            errors.append(f"route {route_id}: invalid status")
        source = route.get("source")
        if not isinstance(source, dict) or not isinstance(source.get("ref"), str) or not source["ref"].strip():
            errors.append(f"route {route_id}: source.ref is required")
        elif source.get("confidence") not in VALID_CONFIDENCE:
            errors.append(f"route {route_id}: source.confidence must be low, medium or high")
        if route.get("status") == "approved" and not route.get("travel_route_ref"):
            errors.append(f"route {route_id}: approved route requires travel_route_ref")

    for edge in collections["edges"]:
        edge_id = edge.get("id", "<unknown>")
        if edge.get("status") not in VALID_EDGE_STATUS:
            errors.append(f"edge {edge_id}: invalid status")
        source = edge.get("source")
        if not isinstance(source, dict) or not isinstance(source.get("ref"), str) or not source["ref"].strip():
            errors.append(f"edge {edge_id}: source.ref is required")
        start, end = edge.get("from_node_id"), edge.get("to_node_id")
        if start not in nodes:
            errors.append(f"edge {edge_id}: unknown from_node_id {start!r}")
        if end not in nodes:
            errors.append(f"edge {edge_id}: unknown to_node_id {end!r}")
        refs = edge.get("route_refs")
        if not isinstance(refs, list) or not refs:
            errors.append(f"edge {edge_id}: route_refs must be a non-empty array")
            refs = []
        for route_ref in refs:
            if route_ref not in routes:
                errors.append(f"edge {edge_id}: unknown route_ref {route_ref!r}")
        if edge.get("status") == "active":
            for node_ref in (start, end):
                if node_ref in nodes and nodes[node_ref].get("status") != "approved":
                    errors.append(f"edge {edge_id}: active edge endpoint {node_ref} is not approved")
            for route_ref in refs:
                if route_ref in routes and routes[route_ref].get("status") != "approved":
                    errors.append(f"edge {edge_id}: active edge route {route_ref} is not approved")

    return errors


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python tools/research/validate_trade_network.py <draft-network.json>")
        return 2
    path = Path(sys.argv[1])
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"{path}: cannot read valid UTF-8 JSON: {exc}")
        return 2
    errors = validate_document(data)
    if errors:
        print("\n".join(errors))
        print(f"Trade-network validation failed: {len(errors)} issue(s).")
        return 1
    print("Trade-network draft data passed structural and approval-gate checks.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
