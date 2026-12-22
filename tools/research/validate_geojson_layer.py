#!/usr/bin/env python3
"""Static GeoJSON quality gates for THERIAN conceptual map layers.

The validator never promotes features. Missing provenance on proposed features
is reported as a warning; checked/approved/implemented features require it.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT_STATUS = {"draft", "checked", "approved", "implemented", "conceptual_prototype", "integrated_design_draft"}
FEATURE_STATUS = {
    "candidate", "candidate_only", "draft", "proposed", "proposed_algorithmic",
    "checked", "approved", "implemented", "inactive", "blocked", "retired",
}
CONFIDENCE = {"low", "medium", "high"}
ID_PATTERN = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+$")


def _positions(geometry: Any, geometry_type: str, path: str, errors: list[str]) -> list[list[float]]:
    """Flatten GeoJSON coordinates to 2D positions while checking nesting."""
    found: list[list[float]] = []

    def point(value: Any, location: str) -> None:
        if not isinstance(value, list) or len(value) < 2:
            errors.append(f"{location}: coordinate must be an array with at least x and z")
            return
        x, z = value[0], value[1]
        if type(x) not in (int, float) or type(z) not in (int, float):
            errors.append(f"{location}: x/z must be numeric (booleans are not coordinates)")
            return
        if not (0 <= x <= 1200 and 0 <= z <= 1200):
            errors.append(f"{location}: coordinate ({x}, {z}) is outside LOCAL_XZ_1200")
        found.append([x, z])

    def line(value: Any, location: str, minimum: int) -> list[list[float]]:
        if not isinstance(value, list):
            errors.append(f"{location}: expected coordinate array")
            return []
        start = len(found)
        for i, item in enumerate(value):
            point(item, f"{location}[{i}]")
        current = found[start:]
        if len(value) < minimum:
            errors.append(f"{location}: requires at least {minimum} positions")
        return current

    coords = geometry.get("coordinates") if isinstance(geometry, dict) else None
    if geometry_type == "Point":
        point(coords, path + ".coordinates")
    elif geometry_type == "LineString":
        line(coords, path + ".coordinates", 2)
    elif geometry_type == "MultiLineString":
        if not isinstance(coords, list) or not coords:
            errors.append(f"{path}.coordinates: expected non-empty MultiLineString")
        else:
            for i, part in enumerate(coords):
                line(part, f"{path}.coordinates[{i}]", 2)
    elif geometry_type == "Polygon":
        if not isinstance(coords, list) or not coords:
            errors.append(f"{path}.coordinates: expected non-empty Polygon rings")
        else:
            for i, ring in enumerate(coords):
                ring_points = line(ring, f"{path}.coordinates[{i}]", 4)
                if len(ring_points) >= 2 and ring_points[0] != ring_points[-1]:
                    errors.append(f"{path}.coordinates[{i}]: polygon ring is not closed")
    elif geometry_type == "MultiPolygon":
        if not isinstance(coords, list) or not coords:
            errors.append(f"{path}.coordinates: expected non-empty MultiPolygon")
        else:
            for p, polygon in enumerate(coords):
                if not isinstance(polygon, list) or not polygon:
                    errors.append(f"{path}.coordinates[{p}]: expected polygon rings")
                    continue
                for r, ring in enumerate(polygon):
                    ring_points = line(ring, f"{path}.coordinates[{p}][{r}]", 4)
                    if len(ring_points) >= 2 and ring_points[0] != ring_points[-1]:
                        errors.append(f"{path}.coordinates[{p}][{r}]: polygon ring is not closed")
    else:
        errors.append(f"{path}: unsupported geometry type {geometry_type!r}")
    return found


def validate_geojson(document: Any) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(document, dict):
        return ["root: expected an object"], warnings
    if document.get("type") != "FeatureCollection":
        errors.append("root.type: expected FeatureCollection")
    coordinate_system = document.get("coordinate_system")
    if coordinate_system is None:
        crs = document.get("crs")
        if isinstance(crs, dict):
            props = crs.get("properties")
            coordinate_system = props.get("name") if isinstance(props, dict) else None
    if coordinate_system != "LOCAL_XZ_1200":
        errors.append("root: coordinate system must be explicitly LOCAL_XZ_1200")
    root_status = document.get("status")
    if root_status is None:
        warnings.append("root.status is absent; feature-level statuses remain authoritative")
    elif root_status not in ROOT_STATUS:
        errors.append("root.status: unknown document status")

    features = document.get("features")
    if not isinstance(features, list):
        return errors + ["features: expected an array"], warnings

    seen: set[str] = set()
    for index, feature in enumerate(features):
        label = f"features[{index}]"
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            errors.append(f"{label}: expected GeoJSON Feature")
            continue
        props = feature.get("properties")
        if not isinstance(props, dict):
            errors.append(f"{label}.properties: expected object")
            continue
        identifier = props.get("id")
        if not isinstance(identifier, str) or not ID_PATTERN.fullmatch(identifier):
            errors.append(f"{label}.properties.id: missing or invalid stable ID")
        elif identifier in seen:
            errors.append(f"{label}.properties.id: duplicate ID {identifier}")
        else:
            seen.add(identifier)
        status = props.get("status")
        for key in ("type", "name"):
            if not isinstance(props.get(key), str) or not props[key].strip():
                if status in {"checked", "approved", "implemented"}:
                    errors.append(f"{label}.properties.{key}: required for an accepted feature")
                else:
                    warnings.append(f"{label} ({identifier}): {key} is missing; add it before approval")
        if not isinstance(props.get("status"), str) or not props["status"].strip():
            errors.append(f"{label}.properties.status: required non-empty string")
        if status not in FEATURE_STATUS:
            errors.append(f"{label}.properties.status: unknown status {status!r}")

        source = props.get("source")
        confidence = props.get("confidence")
        if status in {"checked", "approved", "implemented"}:
            if not isinstance(source, str) or not source.strip():
                errors.append(f"{label} ({identifier}): {status} feature requires source")
            if confidence not in CONFIDENCE:
                errors.append(f"{label} ({identifier}): {status} feature requires low/medium/high confidence")
        elif not source or confidence not in CONFIDENCE:
            warnings.append(f"{label} ({identifier}): provenance incomplete; keep feature non-approved")

        geometry = feature.get("geometry")
        if not isinstance(geometry, dict):
            errors.append(f"{label}.geometry: expected object")
            continue
        _positions(geometry, geometry.get("type"), label + ".geometry", errors)

    if root_status in {"approved", "implemented"}:
        for index, feature in enumerate(features):
            props = feature.get("properties", {}) if isinstance(feature, dict) else {}
            if isinstance(props, dict) and props.get("status") not in {"approved", "implemented"}:
                errors.append(f"root status {document.get('status')} conflicts with feature[{index}] status {props.get('status')!r}")
    return errors, warnings


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python tools/research/validate_geojson_layer.py <layer.geojson>")
        return 2
    path = Path(sys.argv[1])
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"{path}: cannot read valid UTF-8 GeoJSON: {exc}")
        return 2
    errors, warnings = validate_geojson(document)
    for warning in warnings:
        print("WARNING: " + warning)
    for error in errors:
        print("ERROR: " + error)
    if errors:
        print(f"GeoJSON validation failed: {len(errors)} error(s), {len(warnings)} warning(s).")
        return 1
    print(f"GeoJSON structural validation passed: {len(document['features'])} feature(s), {len(warnings)} provenance warning(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
