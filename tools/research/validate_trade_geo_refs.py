#!/usr/bin/env python3
"""Cross-check draft trade-network references against atlas and travel registries.

This validator deliberately does not equate a cartographic trade corridor with a
runtime travel route. Missing optional registries produce warnings; dangling or
incompatible references in supplied registries are errors.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from typing import Any

SETTLEMENT_FEATURE_TYPES = {"settlement", "independent_city", "village", "city", "town", "port", "warehouse", "tower", "temple"}
TRADE_ROUTE_TYPES = {"trade_route"}
APPROVED_SOURCE_STATUSES = {"approved", "implemented"}


def load_json(path: str | None) -> Any:
    if path is None:
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


def atlas_index(data: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        raise ValueError("atlas: expected GeoJSON FeatureCollection")
    result = {}
    for i, feature in enumerate(data.get("features", [])):
        props = feature.get("properties", {}) if isinstance(feature, dict) else {}
        fid = props.get("id")
        if isinstance(fid, str) and fid:
            if fid in result:
                raise ValueError(f"atlas: duplicate feature id {fid!r}")
            result[fid] = props
    return result


def travel_ids(data: Any) -> set[str]:
    if data is None:
        return set()
    if isinstance(data, dict):
        entries = data.get("routes", data.get("features", []))
    elif isinstance(data, list):
        entries = data
    else:
        raise ValueError("travel registry: expected object with routes/features or an array")
    found = set()
    for item in entries:
        if not isinstance(item, dict):
            continue
        props = item.get("properties", item)
        rid = props.get("id")
        if isinstance(rid, str) and rid:
            found.add(rid)
    return found


def validate(trade: Any, atlas: Any = None, travel: Any = None) -> list[str]:
    issues: list[str] = []
    if not isinstance(trade, dict):
        return ["trade network: expected object"]
    features = atlas_index(atlas) if atlas is not None else None
    routes_in_travel = travel_ids(travel)
    if features is None:
        issues.append("WARNING: atlas registry not supplied; atlas feature references were not checked")
    if travel is None:
        issues.append("WARNING: travel registry not supplied; travel_route_ref values remain unresolved")
    nodes = {n.get("id"): n for n in trade.get("nodes", []) if isinstance(n, dict) and isinstance(n.get("id"), str)}
    routes = {r.get("id"): r for r in trade.get("routes", []) if isinstance(r, dict) and isinstance(r.get("id"), str)}

    for node_id, node in nodes.items():
        ref = node.get("atlas_feature_ref")
        if ref is None:
            continue
        if not isinstance(ref, str) or not ref:
            issues.append(f"node {node_id}: atlas_feature_ref must be a non-empty string")
            continue
        if features is None:
            continue
        feature = features.get(ref)
        if feature is None:
            issues.append(f"node {node_id}: unknown atlas feature {ref!r}")
            continue
        ftype, fstatus = feature.get("type"), feature.get("status")
        if ftype not in SETTLEMENT_FEATURE_TYPES:
            issues.append(f"node {node_id}: atlas feature {ref!r} has incompatible type {ftype!r}")
        if node.get("status") == "approved" and fstatus not in APPROVED_SOURCE_STATUSES:
            issues.append(f"node {node_id}: approved node references atlas feature {ref!r} with non-approved status {fstatus!r}")

    for route_id, route in routes.items():
        atlas_ref = route.get("atlas_trade_route_ref")
        if atlas_ref is not None:
            if not isinstance(atlas_ref, str) or not atlas_ref:
                issues.append(f"route {route_id}: atlas_trade_route_ref must be a non-empty string")
            elif features is not None:
                feature = features.get(atlas_ref)
                if feature is None:
                    issues.append(f"route {route_id}: unknown atlas trade-route feature {atlas_ref!r}")
                else:
                    if feature.get("type") not in TRADE_ROUTE_TYPES:
                        issues.append(f"route {route_id}: atlas feature {atlas_ref!r} is not a trade_route")
                    if route.get("status") == "approved" and feature.get("status") not in APPROVED_SOURCE_STATUSES:
                        issues.append(f"route {route_id}: approved route references atlas feature {atlas_ref!r} with non-approved status {feature.get('status')!r}")
        travel_ref = route.get("travel_route_ref")
        if travel_ref is not None:
            if not isinstance(travel_ref, str) or not travel_ref:
                issues.append(f"route {route_id}: travel_route_ref must be a non-empty string")
            elif travel is not None and travel_ref not in routes_in_travel:
                issues.append(f"route {route_id}: travel_route_ref {travel_ref!r} is absent from supplied travel registry")
        if route.get("status") == "approved" and not atlas_ref:
            issues.append(f"route {route_id}: approved route has no atlas_trade_route_ref")
        if route.get("status") == "approved" and not travel_ref:
            issues.append(f"route {route_id}: approved route has no travel_route_ref")

    return issues


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("trade_network")
    parser.add_argument("--atlas")
    parser.add_argument("--travel-registry")
    args = parser.parse_args()
    try:
        issues = validate(load_json(args.trade_network), load_json(args.atlas), load_json(args.travel_registry))
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"cannot validate inputs: {exc}")
        return 2
    errors = [item for item in issues if not item.startswith("WARNING:")]
    print("\n".join(issues) if issues else "Trade/geography references passed.")
    print(f"Trade/geography reference check: {len(errors)} error(s), {len(issues)-len(errors)} warning(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
