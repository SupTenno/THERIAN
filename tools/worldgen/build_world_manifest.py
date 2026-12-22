#!/usr/bin/env python3
"""Build a deterministic manifest joining THERIAN's existing worldgen artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0.0"
ARTIFACTS = {
    "heightmap": "build/surface-first/therian-surface-first-heightmap-16bit.png",
    "heightmap_metadata": "build/surface-first/therian-surface-first-metadata.json",
    "natural_layers": "build/natural-layers/therian-natural-layers.npz",
    "natural_layers_qa": "build/natural-layers/natural-layers-qa.json",
    "derived_rivers": "build/natural-layers/derived-rivers.geojson",
    "spatial_annotations": "build/natural-layers/spatial-annotations.geojson",
    "buildability_sites": "build/natural-layers/buildability-sites.geojson",
    "terrain_bundle": "build/worldgen/terrain.bundle",
    "terrain_bundle_manifest": "build/worldgen/terrain.bundle.json",
}


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read JSON artifact {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def artifact_record(root: Path, relative_path: str) -> dict[str, str]:
    path = root / relative_path
    if not path.is_file():
        raise ValueError(f"Required worldgen artifact does not exist: {relative_path}")
    return {"path": relative_path.replace("\\", "/"), "sha256": sha256_file(path)}


def validate_manifest(manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    required = {
        "schema_version", "world_id", "continent_id", "seed",
        "coordinate_system", "vertical_reference", "regions", "artifacts", "quality", "status",
    }
    missing = required - manifest.keys()
    if missing:
        errors.append(f"Missing manifest fields: {', '.join(sorted(missing))}")
        return errors
    if manifest["schema_version"] != SCHEMA_VERSION:
        errors.append(f"Unsupported schema_version: {manifest['schema_version']}")
    for field in ("world_id", "continent_id"):
        if not isinstance(manifest[field], str) or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,63}", manifest[field]):
            errors.append(f"Invalid stable identifier: {field}")
    if not isinstance(manifest["seed"], int) or isinstance(manifest["seed"], bool):
        errors.append("seed must be an integer")
    coordinate = manifest["coordinate_system"]
    if not isinstance(coordinate, dict):
        errors.append("coordinate_system must be an object")
    else:
        if coordinate.get("raster") != "LOCAL_XZ":
            errors.append("coordinate_system.raster must be LOCAL_XZ")
        if coordinate.get("world") != "MINECRAFT_XZ":
            errors.append("coordinate_system.world must be MINECRAFT_XZ")
        if coordinate.get("column_axis") != "positive_x" or coordinate.get("row_axis") != "positive_z":
            errors.append("Raster axis mapping must be column=+X and row=+Z")
        if coordinate.get("cell_size_blocks") != 1:
            errors.append("coordinate_system.cell_size_blocks must be 1")
        if coordinate.get("origin_status") not in {"provisional_local_origin", "approved_world_origin"}:
            errors.append("coordinate_system.origin_status is invalid")
        if not all(isinstance(coordinate.get(key), int) for key in ("origin_x", "origin_z", "width", "height")):
            errors.append("Coordinate origin and raster dimensions must be integers")
        if isinstance(coordinate.get("width"), int) and coordinate["width"] <= 0:
            errors.append("Raster width must be positive")
        if isinstance(coordinate.get("height"), int) and coordinate["height"] <= 0:
            errors.append("Raster height must be positive")
    vertical = manifest["vertical_reference"]
    if not isinstance(vertical, dict) or vertical.get("axis") != "MINECRAFT_Y":
        errors.append("vertical_reference.axis must be MINECRAFT_Y")
    elif (vertical.get("terrain_heights") != "relative_to_sea_level"
          or not all(isinstance(vertical.get(key), int) for key in ("sea_level_y", "min_y", "max_y_exclusive"))
          or vertical["min_y"] >= vertical["sea_level_y"]
          or vertical["sea_level_y"] >= vertical["max_y_exclusive"]):
        errors.append("vertical_reference contains an invalid Minecraft height range")
    regions = manifest["regions"]
    if not isinstance(regions, list) or not regions:
        errors.append("regions must be a non-empty array")
    else:
        ids = [item.get("region_id") for item in regions if isinstance(item, dict)]
        if len(ids) != len(regions) or len(ids) != len(set(ids)) or any(not isinstance(v, str) or not v for v in ids):
            errors.append("regions must contain unique non-empty region_id values")
    artifacts = manifest["artifacts"]
    if not isinstance(artifacts, dict) or set(ARTIFACTS) - artifacts.keys():
        errors.append("artifacts must contain every required worldgen artifact")
    else:
        for name, record in artifacts.items():
            if not isinstance(record, dict):
                errors.append(f"artifacts.{name} must be an object")
                continue
            if not isinstance(record.get("path"), str) or not record["path"]:
                errors.append(f"artifacts.{name}.path is required")
            if not isinstance(record.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"]):
                errors.append(f"artifacts.{name}.sha256 must be a lowercase SHA-256 digest")
    quality = manifest["quality"]
    quality_fields = {
        "all_land_cells_have_drainage", "river_mouths_reach_coast",
        "uphill_flow_violations", "buildability_status", "spatial_status",
        "paper_bundle_format_version",
    }
    if not isinstance(quality, dict) or quality_fields - quality.keys():
        errors.append("quality must contain all required QA fields")
    else:
        if not isinstance(quality["all_land_cells_have_drainage"], bool):
            errors.append("quality.all_land_cells_have_drainage must be boolean")
        if not isinstance(quality["river_mouths_reach_coast"], bool):
            errors.append("quality.river_mouths_reach_coast must be boolean")
        if (not isinstance(quality["uphill_flow_violations"], int)
                or isinstance(quality["uphill_flow_violations"], bool)
                or quality["uphill_flow_violations"] < 0):
            errors.append("quality.uphill_flow_violations must be a non-negative integer")
        for key in ("buildability_status", "spatial_status"):
            if not isinstance(quality[key], str):
                errors.append(f"quality.{key} must be a string")
        if (not isinstance(quality["paper_bundle_format_version"], int)
                or isinstance(quality["paper_bundle_format_version"], bool)
                or quality["paper_bundle_format_version"] < 1):
            errors.append("quality.paper_bundle_format_version must be a positive integer")
    if manifest["status"] != "candidate_only":
        errors.append("Manifest status must remain candidate_only until world approval")
    return errors


def build_manifest(
    root: Path,
    world_id: str,
    continent_id: str,
    origin_x: int,
    origin_z: int,
) -> dict[str, Any]:
    paths = {key: root / value for key, value in ARTIFACTS.items()}
    for key, path in paths.items():
        if not path.is_file():
            raise ValueError(f"Required artifact '{key}' is missing: {path}")

    heightmap_meta = read_json(paths["heightmap_metadata"])
    natural_qa = read_json(paths["natural_layers_qa"])
    bundle_meta = read_json(paths["terrain_bundle_manifest"])
    buildability = read_json(paths["buildability_sites"])
    spatial = read_json(paths["spatial_annotations"])

    resolution = heightmap_meta.get("resolution")
    if not isinstance(resolution, list) or len(resolution) != 2:
        raise ValueError("Heightmap metadata has no valid resolution")
    width, height = resolution
    if not all(isinstance(value, int) and value > 0 for value in (width, height)):
        raise ValueError("Heightmap resolution must contain positive integers")
    if bundle_meta.get("resolution") != [width, height]:
        raise ValueError("Terrain bundle resolution does not match the source heightmap")
    if bundle_meta.get("world_origin") != [origin_x, origin_z]:
        raise ValueError("Terrain bundle origin does not match manifest origin")
    if natural_qa.get("all_land_cells_have_drainage") is not True:
        raise ValueError("Natural-layer QA did not confirm drainage for every land cell")
    if natural_qa.get("river_mouths_reach_coast") is not True:
        raise ValueError("Natural-layer QA did not confirm that river mouths reach the coast")
    if natural_qa.get("uphill_flow_violations") != 0:
        raise ValueError("Natural-layer QA reported uphill drainage violations")
    if buildability.get("metadata", {}).get("status") != "planning_candidates_only":
        raise ValueError("Buildability output is not marked planning_candidates_only")
    if spatial.get("metadata", {}).get("coordinate_system") != "LOCAL_XZ_1200":
        raise ValueError("Spatial annotations use an unknown coordinate system")

    source_regions = natural_qa.get("regions")
    if not isinstance(source_regions, list) or not source_regions:
        raise ValueError("Natural-layer QA report contains no region registry")
    regions = []
    for region in source_regions:
        if not isinstance(region, dict) or not region.get("id"):
            raise ValueError("Invalid region record in natural-layer QA report")
        regions.append({
            "region_id": str(region["id"]),
            "name": str(region.get("name", region["id"])),
            "base_biome": str(region.get("base_biome", "minecraft:plains")),
        })

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "world_id": world_id,
        "continent_id": continent_id,
        "seed": heightmap_meta.get("seed"),
        "coordinate_system": {
            "world": "MINECRAFT_XZ",
            "raster": "LOCAL_XZ",
            "origin_x": origin_x,
            "origin_z": origin_z,
            "width": width,
            "height": height,
            "cell_size_blocks": 1,
            "column_axis": "positive_x",
            "row_axis": "positive_z",
            "origin_status": "provisional_local_origin",
        },
        "vertical_reference": {
            "axis": "MINECRAFT_Y",
            "sea_level_y": bundle_meta.get("sea_level_y"),
            "min_y": bundle_meta.get("world_height", {}).get("min_y"),
            "max_y_exclusive": bundle_meta.get("world_height", {}).get("max_y_exclusive"),
            "terrain_heights": "relative_to_sea_level",
        },
        "regions": regions,
        "artifacts": {
            key: artifact_record(root, relative_path)
            for key, relative_path in ARTIFACTS.items()
        },
        "quality": {
            "all_land_cells_have_drainage": natural_qa.get("all_land_cells_have_drainage") is True,
            "river_mouths_reach_coast": natural_qa.get("river_mouths_reach_coast") is True,
            "uphill_flow_violations": natural_qa.get("uphill_flow_violations"),
            "buildability_status": buildability.get("metadata", {}).get("status"),
            "spatial_status": spatial.get("metadata", {}).get("status"),
            "paper_bundle_format_version": bundle_meta.get("format_version"),
        },
        "status": "candidate_only",
    }
    errors = validate_manifest(manifest)
    if errors:
        raise ValueError("Manifest validation failed: " + "; ".join(errors))
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, default=Path("build/worldgen/world-manifest.json"))
    parser.add_argument("--world-id", default="therian")
    parser.add_argument("--continent-id", default="continent-01")
    parser.add_argument("--origin-x", type=int, default=0)
    parser.add_argument("--origin-z", type=int, default=0)
    args = parser.parse_args()

    root = args.root.resolve()
    manifest = build_manifest(root, args.world_id, args.continent_id, args.origin_x, args.origin_z)
    output = args.output if args.output.is_absolute() else root / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(output),
        "schema_version": SCHEMA_VERSION,
        "world_id": manifest["world_id"],
        "continent_id": manifest["continent_id"],
        "seed": manifest["seed"],
        "regions": len(manifest["regions"]),
        "artifacts": len(manifest["artifacts"]),
        "status": manifest["status"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
