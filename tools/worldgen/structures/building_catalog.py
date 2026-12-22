#!/usr/bin/env python3
"""Validated, canonical reader for THERIAN building and settlement catalog data."""
from __future__ import annotations

import json
from pathlib import Path
from types import MappingProxyType

CATALOG_PATH = (
    Path(__file__).resolve().parents[3]
    / "world-generation"
    / "structures"
    / "catalog"
    / "buildings.json"
)


def _load_catalog(path: Path = CATALOG_PATH) -> tuple[dict[str, tuple[str, ...]], dict[str, tuple[int, int]], dict[str, tuple[int, int, int]]]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Cannot load THERIAN building catalog at {path}: {exc}") from exc

    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise ValueError("Unsupported THERIAN building catalog schema")
    entries = document.get("entries")
    settlement_types = document.get("settlement_types")
    if not isinstance(entries, list) or not isinstance(settlement_types, dict):
        raise ValueError("Building catalog requires entries and settlement_types")

    footprints: dict[str, tuple[int, int]] = {}
    dimensions: dict[str, tuple[int, int, int]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Building catalog entries must be objects")
        building_id = entry.get("id")
        footprint = entry.get("footprint")
        if not isinstance(building_id, str) or not building_id:
            raise ValueError("Every building catalog entry requires an ID")
        if building_id in footprints:
            raise ValueError(f"Duplicate building ID: {building_id}")
        if (not isinstance(footprint, list) or len(footprint) != 2
                or any(type(value) is not int or value < 1 for value in footprint)):
            raise ValueError(f"Invalid footprint for building {building_id}")
        raw_dimensions = entry.get("dimensions")
        if (not isinstance(raw_dimensions, list) or len(raw_dimensions) != 3
                or any(type(value) is not int or value < 1 for value in raw_dimensions)):
            raise ValueError(f"Invalid dimensions for building {building_id}")
        if (raw_dimensions[0], raw_dimensions[2]) != (footprint[0], footprint[1]):
            raise ValueError(f"Footprint does not match X/Z dimensions for building {building_id}")
        footprints[building_id] = (footprint[0], footprint[1])
        dimensions[building_id] = tuple(raw_dimensions)

    archetypes: dict[str, tuple[str, ...]] = {}
    for settlement_type, building_ids in settlement_types.items():
        if not isinstance(settlement_type, str) or not settlement_type:
            raise ValueError("Settlement type IDs must be non-empty strings")
        if (not isinstance(building_ids, list) or not building_ids
                or any(not isinstance(value, str) for value in building_ids)):
            raise ValueError(f"Settlement type {settlement_type} must list building IDs")
        if len(set(building_ids)) != len(building_ids):
            raise ValueError(f"Settlement type {settlement_type} contains duplicate buildings")
        unknown = sorted(set(building_ids) - footprints.keys())
        if unknown:
            raise ValueError(f"Settlement type {settlement_type} references unknown buildings: {unknown}")
        archetypes[settlement_type] = tuple(building_ids)

    return archetypes, footprints, dimensions


_ARCHETYPES, _FOOTPRINTS, _DIMENSIONS = _load_catalog()
ARCHETYPES = MappingProxyType(_ARCHETYPES)
FOOTPRINTS = MappingProxyType(_FOOTPRINTS)
DIMENSIONS = MappingProxyType(_DIMENSIONS)
