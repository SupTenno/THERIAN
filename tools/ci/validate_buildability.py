#!/usr/bin/env python3
"""Validate candidate buildability footprints against source natural-layer rasters."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
GEOJSON = ROOT / "build/natural-layers/buildability-sites.geojson"
LAYERS = ROOT / "build/natural-layers/therian-natural-layers.npz"
SITE_TYPES = {
    "capital", "city", "town", "village", "fortress",
    "port", "farm", "outpost", "dungeon_entrance",
}


def main() -> int:
    if not GEOJSON.is_file() or not LAYERS.is_file():
        print("Buildability GeoJSON or source natural layers are missing")
        return 1

    with np.load(LAYERS, allow_pickle=False) as archive:
        land = archive["land"].astype(bool)
        water = archive["river_mask"].astype(bool) | archive["lake_mask"].astype(bool)
    document = json.loads(GEOJSON.read_text(encoding="utf-8"))
    metadata = document.get("metadata", {})
    errors: list[str] = []

    if metadata.get("schema_version") != 1:
        errors.append("Unexpected buildability schema version")
    if metadata.get("coordinate_system") != "LOCAL_XZ":
        errors.append("Buildability coordinates must remain local X/Z")
    if metadata.get("cell_size_blocks") != 1:
        errors.append("Expected one raster cell per horizontal Minecraft block")
    if metadata.get("status") != "planning_candidates_only":
        errors.append("Buildability output must remain planning-only")
    if metadata.get("no_structures_generated") is not True:
        errors.append("Buildability output must not claim generated structures")
    if metadata.get("no_terrain_modified") is not True:
        errors.append("Buildability output must not claim terrain modification")

    rejection_counts = metadata.get("rejected_candidate_counts")
    rejection_reasons = metadata.get("rejected_candidate_reasons")
    search_diagnostics = metadata.get("candidate_search_diagnostics")
    limits = metadata.get("site_type_limits")
    for field, value in (
        ("rejected_candidate_counts", rejection_counts),
        ("rejected_candidate_reasons", rejection_reasons),
        ("candidate_search_diagnostics", search_diagnostics),
        ("site_type_limits", limits),
    ):
        if not isinstance(value, dict) or set(value) != SITE_TYPES:
            errors.append(f"{field} must contain all nine site types")
    if isinstance(rejection_counts, dict):
        for kind, count in rejection_counts.items():
            if not isinstance(count, int) or count < 0:
                errors.append(f"{kind}: rejected candidate count must be non-negative")
    if isinstance(rejection_reasons, dict):
        for kind, reasons in rejection_reasons.items():
            if not isinstance(reasons, dict) or any(
                not isinstance(reason, str) or not isinstance(count, int) or count < 0
                for reason, count in reasons.items()
            ):
                errors.append(f"{kind}: malformed rejection reason counts")
    if isinstance(search_diagnostics, dict):
        for kind, diagnostic in search_diagnostics.items():
            if not isinstance(diagnostic, dict):
                errors.append(f"{kind}: missing candidate search diagnostics")
                continue
            for field in ("candidate_centres_total", "shortlist_evaluated", "candidate_limit", "accepted_count"):
                if not isinstance(diagnostic.get(field), int) or diagnostic[field] < 0:
                    errors.append(f"{kind}: invalid candidate search field {field}")
            if diagnostic.get("stopped_at_candidate_limit") is True and (
                diagnostic.get("accepted_count") != diagnostic.get("candidate_limit")
            ):
                errors.append(f"{kind}: candidate limit flag does not match accepted count")

    features = document.get("features", [])
    if not features:
        errors.append("No buildability footprint candidates were generated")
    ids: set[str] = set()
    occupied: list[tuple[int, int, int, int, str]] = []
    for feature in features:
        props = feature.get("properties", {})
        site_id = props.get("id", "<missing-id>")
        kind = props.get("site_type")
        if site_id in ids:
            errors.append(f"{site_id}: duplicate stable ID")
        ids.add(site_id)
        if kind not in SITE_TYPES:
            errors.append(f"{site_id}: unknown site type {kind!r}")
            continue
        if isinstance(limits, dict) and isinstance(limits.get(kind), int):
            if sum(1 for item in features if item.get("properties", {}).get("site_type") == kind) > limits[kind]:
                errors.append(f"{kind}: output exceeds its declared candidate limit")
        if not re.fullmatch(r"SITE-[A-Z_]+-[0-9A-F]{12}", site_id):
            errors.append(f"{site_id}: malformed stable ID")
        if props.get("status") != "candidate_only":
            errors.append(f"{site_id}: candidate has an invalid status")
        if props.get("construction") is not False or props.get("grading_approved") is not False:
            errors.append(f"{site_id}: planning candidate claims construction or grading approval")
        if feature.get("geometry", {}).get("type") != "Polygon":
            errors.append(f"{site_id}: footprint must be a Polygon")
            continue
        rings = feature["geometry"].get("coordinates", [])
        if len(rings) != 1 or len(rings[0]) != 5:
            errors.append(f"{site_id}: footprint must be one closed rectangle ring")
            continue

        x0, z0, x1, z1 = props.get("bounds_local_xz", [None] * 4)
        width, depth = props.get("footprint_width_blocks"), props.get("footprint_depth_blocks")
        if None in (x0, z0, x1, z1, width, depth):
            errors.append(f"{site_id}: missing footprint dimensions or bounds")
            continue
        if x1 - x0 != width or z1 - z0 != depth:
            errors.append(f"{site_id}: footprint bounds do not match declared dimensions")
            continue
        if x0 < 0 or z0 < 0 or x1 > land.shape[1] or z1 > land.shape[0]:
            errors.append(f"{site_id}: footprint is outside the source raster")
            continue
        expected_ring = [[x0, z0], [x1, z0], [x1, z1], [x0, z1], [x0, z0]]
        if rings[0] != expected_ring:
            errors.append(f"{site_id}: polygon does not match its integer bounds")
        if not np.all(land[z0:z1, x0:x1]):
            errors.append(f"{site_id}: footprint contains non-land cells")
        if np.any(water[z0:z1, x0:x1]):
            errors.append(f"{site_id}: footprint overlaps a river or lake")
        if props.get("estimated_cut_blocks3", -1) < 0 or props.get("estimated_fill_blocks3", -1) < 0:
            errors.append(f"{site_id}: earthworks estimates must be non-negative")
        if props.get("suitability_score", 0) <= 0:
            errors.append(f"{site_id}: suitability score must be positive")

        for ox0, oz0, ox1, oz1, other_id in occupied:
            if x0 < ox1 and x1 > ox0 and z0 < oz1 and z1 > oz0:
                errors.append(f"{site_id}: overlaps candidate footprint {other_id}")
                break
        occupied.append((x0, z0, x1, z1, site_id))

        world_bounds = props.get("bounds_world_xz")
        origin = metadata.get("world_origin")
        if origin is None and world_bounds is not None:
            errors.append(f"{site_id}: world bounds exist without an explicit world origin")
        if origin is not None:
            expected_world = [
                origin["x"] + x0, origin["z"] + z0,
                origin["x"] + x1, origin["z"] + z1,
            ]
            if world_bounds != expected_world:
                errors.append(f"{site_id}: world bounds do not match origin plus local bounds")

    if errors:
        print("\n".join(errors))
        print(f"Buildability QA failed: {len(errors)} issue(s).")
        return 1

    counts: dict[str, int] = {}
    for feature in features:
        kind = feature["properties"]["site_type"]
        counts[kind] = counts.get(kind, 0) + 1
    print(json.dumps({
        "status": "passed",
        "candidate_count": len(features),
        "counts_by_type": counts,
        "no_overlaps": True,
        "no_water_overlap": True,
        "no_terrain_modified": True,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
