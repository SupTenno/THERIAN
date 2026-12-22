#!/usr/bin/env python3
"""Validate draft THERIAN trade-network references and approval gates.

Uses only the Python standard library. This is a static data-contract validator,
not a runtime simulation or a substitute for travel/economy subsystem tests.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

VALID_CONFIDENCE = {"low", "medium", "high"}
VALID_NODE_STATUS = {"candidate", "draft", "checked", "approved", "inactive"}
VALID_NODE_TYPES = {"settlement", "warehouse", "port", "transfer_point", "landmark"}
VALID_ROUTE_STATUS = {"candidate", "draft", "checked", "approved", "blocked", "retired"}
VALID_EDGE_STATUS = {"proposed", "active", "restricted", "suspended", "retired"}
ID_PATTERNS = {
    "node": re.compile(r"^(SET|LAND|NODE)-[A-Z0-9-]+$"),
    "route": re.compile(r"^ROUTE-[A-Z0-9-]+$"),
    "edge": re.compile(r"^TRADE-[A-Z0-9-]+$"),
}


def _unique_index(items: list[dict[str, Any]], key: str, label: str, errors: list[str]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(items):
        identifier = item.get(key)
        if not isinstance(identifier, str) or not identifier.strip():
            errors.append(f"{label}[{index}]: missing non-empty {key}")
            continue
        if not ID_PATTERNS[label].fullmatch(identifier):
            errors.append(f"{label}[{index}]: invalid stable {key} format {identifier!r}")
        if identifier in result:
            errors.append(f"{label}[{index}]: duplicate {key} {identifier!r}")
            continue
        result[identifier] = item
    return result


def _valid_provenance(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and isinstance(value.get("ref"), str)
        and bool(value["ref"].strip())
        and value.get("confidence") in VALID_CONFIDENCE
    )


def validate_document(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["root: expected an object"]

    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        errors.append("schema_version: expected integer 1")
    coordinate_system_id = data.get("coordinate_system_id")
    if not isinstance(coordinate_system_id, str) or not coordinate_system_id.strip():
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

    nodes = _unique_index(collections["nodes"], "id", "node", errors)
    routes = _unique_index(collections["routes"], "id", "route", errors)
    _unique_index(collections["edges"], "id", "edge", errors)

    for node_id, node in nodes.items():
        if node.get("type") not in VALID_NODE_TYPES:
            errors.append(f"node {node_id}: invalid type")
        if node.get("status") not in VALID_NODE_STATUS:
            errors.append(f"node {node_id}: invalid status")
        if not _valid_provenance(node.get("source")):
            errors.append(f"node {node_id}: source.ref and valid source.confidence are required")
        if "local_position" in node and "game_position" in node:
            errors.append(f"node {node_id}: local_position and game_position cannot coexist before an explicit transform contract")
        local = node.get("local_position")
        if local is not None:
            if not isinstance(local, dict) or any(type(local.get(k)) not in (int, float) for k in ("x", "z")):
                errors.append(f"node {node_id}: local_position requires numeric x and z (booleans are not coordinates)")
            elif coordinate_system_id == "LOCAL_XZ_1200" and not (0 <= local["x"] <= 1200 and 0 <= local["z"] <= 1200):
                errors.append(f"node {node_id}: local_position is outside LOCAL_XZ_1200 bounds")
            elif coordinate_system_id != "LOCAL_XZ_1200":
                errors.append(f"node {node_id}: local_position uses unsupported coordinate_system_id {coordinate_system_id!r}")
        game = node.get("game_position")
        if game is not None and (
            not isinstance(game, dict)
            or not isinstance(game.get("world_id"), str)
            or not game["world_id"].strip()
            or type(game.get("x")) is not int
            or type(game.get("z")) is not int
        ):
            errors.append(f"node {node_id}: game_position requires world_id and integer x/z")

    for route_id, route in routes.items():
        if route.get("status") not in VALID_ROUTE_STATUS:
            errors.append(f"route {route_id}: invalid status")
        if not _valid_provenance(route.get("source")):
            errors.append(f"route {route_id}: source.ref and valid source.confidence are required")
        travel_ref = route.get("travel_route_ref")
        if route.get("status") == "approved" and (not isinstance(travel_ref, str) or not travel_ref.strip()):
            errors.append(f"route {route_id}: approved route requires travel_route_ref")

    for edge in collections["edges"]:
        edge_id = edge.get("id", "<unknown>")
        if edge.get("status") not in VALID_EDGE_STATUS:
            errors.append(f"edge {edge_id}: invalid status")
        if not _valid_provenance(edge.get("source")):
            errors.append(f"edge {edge_id}: source.ref and valid source.confidence are required")
        start, end = edge.get("from_node_id"), edge.get("to_node_id")
        if not isinstance(start, str) or start not in nodes:
            errors.append(f"edge {edge_id}: unknown from_node_id {start!r}")
        if not isinstance(end, str) or end not in nodes:
            errors.append(f"edge {edge_id}: unknown to_node_id {end!r}")
        refs = edge.get("route_refs")
        if not isinstance(refs, list) or not refs or any(not isinstance(ref, str) for ref in refs):
            errors.append(f"edge {edge_id}: route_refs must be a non-empty array of strings")
            refs = []
        elif len(set(refs)) != len(refs):
            errors.append(f"edge {edge_id}: route_refs must not contain duplicates")
        for route_ref in refs:
            if route_ref not in routes:
                errors.append(f"edge {edge_id}: unknown route_ref {route_ref!r}")
        if edge.get("status") == "active":
            for node_ref in (start, end):
                if isinstance(node_ref, str) and node_ref in nodes and nodes[node_ref].get("status") != "approved":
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
