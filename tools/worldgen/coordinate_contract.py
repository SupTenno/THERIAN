"""Shared coordinate and fingerprint checks for the THERIAN terrain bundle."""

from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path
from typing import Any

from tools.worldgen.export_terrain_bundle import CELL, FORMAT_VERSION, HEADER, MAGIC


CONTRACT_VERSION = 1
LOCAL_COORDINATES = "LOCAL_XZ"
WORLD_COORDINATES = "MINECRAFT_BLOCK_XZ"
LOCAL_ORIGIN_STATUS = "local_generation_origin_only"


def _require_int(value: Any, label: str) -> int:
    if type(value) is not int:
        raise ValueError(f"{label} must be an integer")
    return value


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _regular_file(path: Path, label: str) -> Path:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be a regular file (symbolic links are not allowed)")
    return path


def load_bundle_coordinate_manifest(bundle_path: Path, layers_path: Path) -> dict[str, Any]:
    """Validate manifest, binary header, source layers and coordinate frame as one unit.

    The planner consumes the canonical NPZ layers but places in Minecraft block
    coordinates. The companion bundle manifest is the single source of truth
    for the LOCAL_XZ -> MINECRAFT_BLOCK_XZ origin transform and both fingerprints.
    """
    bundle_path = _regular_file(Path(bundle_path), "terrain bundle")
    layers_path = _regular_file(Path(layers_path), "natural-layer source")
    manifest_path = Path(str(bundle_path) + ".json")
    manifest_path = _regular_file(manifest_path, "terrain bundle manifest")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exception:
        raise ValueError(f"could not read terrain bundle manifest: {exception}") from exception
    if not isinstance(manifest, dict):
        raise ValueError("terrain bundle manifest must be a JSON object")

    actual_bundle_sha = sha256_file(bundle_path)
    actual_layers_sha = sha256_file(layers_path)
    if manifest.get("format_version") != FORMAT_VERSION:
        raise ValueError("unsupported terrain bundle format_version")
    if manifest.get("coordinate_contract_version") != CONTRACT_VERSION:
        raise ValueError("unsupported or missing coordinate_contract_version")
    if manifest.get("raster_coordinate_system") != LOCAL_COORDINATES:
        raise ValueError("manifest raster_coordinate_system must be LOCAL_XZ")
    if manifest.get("world_coordinate_system") != WORLD_COORDINATES:
        raise ValueError("manifest world_coordinate_system must be MINECRAFT_BLOCK_XZ")
    if manifest.get("coordinate_system") != LOCAL_COORDINATES:
        raise ValueError("legacy manifest coordinate_system must remain LOCAL_XZ")
    if manifest.get("cell_addressing") != "integer_block_columns":
        raise ValueError("manifest cell_addressing must be integer_block_columns")
    if manifest.get("origin_status") != LOCAL_ORIGIN_STATUS:
        raise ValueError("manifest origin_status must be local_generation_origin_only")
    if manifest.get("world_origin_status") != "local_generation_origin_not_global_lore_coordinates":
        raise ValueError("manifest world_origin_status is missing or invalid")
    if manifest.get("sha256") != actual_bundle_sha or manifest.get("source_bundle_sha256") != actual_bundle_sha:
        raise ValueError("terrain bundle fingerprint does not match its manifest")
    if manifest.get("source_layers_sha256") != actual_layers_sha:
        raise ValueError("natural-layer source fingerprint does not match the terrain bundle manifest")

    with bundle_path.open("rb") as stream:
        header_bytes = stream.read(HEADER.size)
    if len(header_bytes) != HEADER.size:
        raise ValueError("terrain bundle header is truncated")
    magic, width, height, sea_level, min_y, max_y, header_origin_x, header_origin_z, spawn_x, spawn_z = HEADER.unpack(header_bytes)
    if magic != MAGIC:
        raise ValueError("terrain bundle signature is not THERIAN1")
    if width < 16 or height < 16:
        raise ValueError("terrain bundle dimensions are invalid")
    if bundle_path.stat().st_size != HEADER.size + width * height * CELL.itemsize:
        raise ValueError("terrain bundle size does not match its dimensions")
    if not (0 <= spawn_x < width and 0 <= spawn_z < height):
        raise ValueError("terrain bundle spawn candidate is outside the raster")

    origin_x = _require_int(manifest.get("origin_x"), "manifest origin_x")
    origin_z = _require_int(manifest.get("origin_z"), "manifest origin_z")
    resolution = manifest.get("resolution")
    if (not isinstance(resolution, list) or len(resolution) != 2
            or resolution != [width, height]):
        raise ValueError("manifest resolution does not match the THERIAN1 header")
    world_origin = manifest.get("world_origin")
    if world_origin != [origin_x, origin_z]:
        raise ValueError("manifest world_origin does not match origin_x/origin_z")
    if (origin_x != header_origin_x or origin_z != header_origin_z):
        raise ValueError("manifest world origin does not match the THERIAN1 header")
    if (origin_x < -2_147_483_648 or origin_z < -2_147_483_648
            or origin_x + width - 1 > 2_147_483_647
            or origin_z + height - 1 > 2_147_483_647):
        raise ValueError("terrain bundle world coordinates exceed Minecraft int range")

    return {
        "coordinate_contract_version": CONTRACT_VERSION,
        "coordinate_system": WORLD_COORDINATES,
        "origin_status": LOCAL_ORIGIN_STATUS,
        "origin_x": origin_x,
        "origin_z": origin_z,
        "width": width,
        "height": height,
        "source_bundle_sha256": actual_bundle_sha,
        "source_layers_sha256": actual_layers_sha,
        "sea_level_y": sea_level,
        "min_y": min_y,
        "max_y": max_y,
    }
