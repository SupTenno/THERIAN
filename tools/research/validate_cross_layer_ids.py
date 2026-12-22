#!/usr/bin/env python3
"""Check stable identifiers and approval gates across THERIAN map/registry layers.

This audit is intentionally non-destructive. It reports proposals absent from the
source registry as warnings and never promotes or repairs source data.
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path
from typing import Any

REGISTRY_ROW = re.compile(r"^\|\s*([A-Z][A-Z0-9-]+)\s*\|\s*([^|]+)", re.M)
APPROVED = {"approved", "implemented"}
EXPECTED_TYPES = {"Город авантюристов": "independent_city", "Деревня": "village", "Торговая башня": "tower", "Храм": "temple"}
NON_FEATURE_REGISTRY_IDS = {"POL-KINGDOM", "LAND-UNKNOWN"}
REGISTRY_FEATURE_TYPES = {"independent_city", "city", "village", "town", "port", "tower", "temple"}


def registry_entries(markdown: str) -> dict[str, str]:
    entries: dict[str, str] = {}
    for match in REGISTRY_ROW.finditer(markdown):
        identifier, label = match.groups()
        if identifier in {"ID"}:
            continue
        entries[identifier] = label.strip()
    return entries


def audit(atlases: list[dict[str, Any]], registry: dict[str, str],
          optional_layers: list[dict[str, Any]] | None = None) -> dict[str, list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    seen: dict[str, str] = {}
    features: dict[str, dict[str, Any]] = {}

    for layer_index, layer in enumerate(atlases):
        if not isinstance(layer, dict):
            errors.append(f"atlas[{layer_index}]: expected object")
            continue
        items = layer.get("features")
        if not isinstance(items, list):
            errors.append(f"atlas[{layer_index}]: features must be an array")
            continue
        for index, feature in enumerate(items):
            props = feature.get("properties") if isinstance(feature, dict) else None
            props = props if isinstance(props, dict) else {}
            identifier = props.get("id")
            if not isinstance(identifier, str) or not identifier.strip():
                errors.append(f"atlas[{layer_index}].features[{index}]: missing id")
                continue
            if identifier in seen:
                errors.append(f"duplicate id {identifier!r} across {seen[identifier]} and atlas[{layer_index}]")
                continue
            seen[identifier] = f"atlas[{layer_index}]"
            features[identifier] = props
            if not isinstance(props.get("type"), str) or not props["type"].strip():
                errors.append(f"{identifier}: missing feature type")
            status = props.get("status")
            if status in APPROVED and not (
                isinstance(props.get("source"), (str, dict)) and props.get("source")
                and props.get("confidence") in {"low", "medium", "high"}
            ):
                errors.append(f"{identifier}: {status} requires source and confidence")

    for layer_index, layer in enumerate(optional_layers or []):
        if not isinstance(layer, dict):
            warnings.append(f"optional layer[{layer_index}]: unavailable or malformed; skipped")
            continue
        for index, feature in enumerate(layer.get("features", [])):
            props = feature.get("properties") if isinstance(feature, dict) else {}
            props = props if isinstance(props, dict) else {}
            identifier = props.get("id")
            if not isinstance(identifier, str) or not identifier:
                warnings.append(f"optional layer[{layer_index}].features[{index}]: missing id")
                continue
            if identifier in seen:
                errors.append(f"duplicate id {identifier!r} across {seen[identifier]} and optional layer[{layer_index}]")
            else:
                seen[identifier] = f"optional layer[{layer_index}]"

    for identifier, label in registry.items():
        if identifier in NON_FEATURE_REGISTRY_IDS:
            continue
        if identifier not in features:
            aliases = [fid for fid in features if fid.startswith(identifier + "-") or identifier.startswith(fid + "-")]
            suffix = f"; possible related atlas IDs: {', '.join(aliases)}" if aliases else ""
            warnings.append(f"registry id {identifier!r} ({label}) has no exact atlas match{suffix}")
        else:
            expected = EXPECTED_TYPES.get(label)
            actual = features[identifier].get("type")
            if expected and actual != expected:
                errors.append(f"{identifier}: registry type {expected!r} does not match atlas type {actual!r}")

    for identifier, props in features.items():
        if identifier not in registry and props.get("type") in REGISTRY_FEATURE_TYPES:
            warnings.append(f"atlas id {identifier!r} ({props.get('type', 'unknown type')}) is absent from source settlement/landmark registry; keep as proposal until reconciled")
    return {"errors": errors, "warnings": warnings}


def load_json(path: str) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main() -> int:
    if len(sys.argv) not in (3, 4):
        print("Usage: validate_cross_layer_ids.py <registry.md> <atlas.geojson> [optional-layer.geojson]")
        return 2
    try:
        registry_text = Path(sys.argv[1]).read_text(encoding="utf-8")
        optional = [load_json(sys.argv[3])] if len(sys.argv) == 4 else []
        result = audit([load_json(sys.argv[2])], registry_entries(registry_text), optional)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result["errors"] else 0
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"Cannot audit cross-layer IDs: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
