"""Shared raster-grid contract for THERIAN LOCAL_XZ world-generation data.

This module defines indexing semantics only. It does not define Minecraft world
origin/scale or convert local coordinates to block coordinates.
"""
from __future__ import annotations

from typing import Any
import math

GRID_ID = "LOCAL_XZ_1200"
GRID_WIDTH = 1200
GRID_HEIGHT = 1200
COORDINATE_SYSTEM = "LOCAL_XZ_1200"
COLUMN_AXIS = "+X"
ROW_AXIS = "+Z"
INDEXING = "python_round_nearest_integer"
MIN_INDEX = 0
MAX_INDEX_X = GRID_WIDTH - 1
MAX_INDEX_Z = GRID_HEIGHT - 1


def canonical_metadata() -> dict[str, Any]:
    """Return the required metadata for a 1200x1200 LOCAL_XZ raster."""
    return {
        "grid_id": GRID_ID,
        "coordinate_system": COORDINATE_SYSTEM,
        "width": GRID_WIDTH,
        "height": GRID_HEIGHT,
        "column_axis": COLUMN_AXIS,
        "row_axis": ROW_AXIS,
        "indexing": INDEXING,
        "game_origin_set": False,
        "game_scale_set": False,
    }


def validate_metadata(metadata: Any, shape: tuple[int, ...] | None = None) -> list[str]:
    """Return validation errors; missing metadata is never silently accepted."""
    if not isinstance(metadata, dict):
        return ["raster metadata must be an object"]
    expected = canonical_metadata()
    errors = []
    for key, value in expected.items():
        if key not in metadata:
            errors.append(f"missing metadata field: {key}")
        elif metadata[key] != value or type(metadata[key]) is not type(value):
            errors.append(f"invalid metadata field: {key}")
    if shape is not None and tuple(shape) != (GRID_HEIGHT, GRID_WIDTH):
        errors.append("raster shape must be (1200, 1200) in [z, x] order")
    return errors


def local_xz_to_cell(x: Any, z: Any) -> tuple[int, int]:
    """Map LOCAL_XZ coordinates to (column, row) using Python round semantics."""
    for name, value in (("x", x), ("z", z)):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be a finite number")
        if not math.isfinite(value):
            raise ValueError(f"{name} must be a finite number")
    column, row = int(round(x)), int(round(z))
    if not (MIN_INDEX <= column <= MAX_INDEX_X and MIN_INDEX <= row <= MAX_INDEX_Z):
        raise ValueError("coordinate maps outside the 1200x1200 raster")
    return column, row


def metadata_json() -> str:
    """Serialize canonical raster metadata for storage inside NPZ archives."""
    import json
    return json.dumps(canonical_metadata(), sort_keys=True, separators=(",", ":"))


def validate_raster_array(array: Any, name: str = "raster") -> list[str]:
    """Validate one raster payload against the shared [z, x] grid shape."""
    shape = getattr(array, "shape", None)
    if shape is None:
        return [f"{name} has no array shape"]
    if tuple(shape) != (GRID_HEIGHT, GRID_WIDTH):
        return [f"{name} shape must be (1200, 1200) in [z, x] order"]
    return []


def validate_npz_archive(archive: Any, required_arrays: tuple[str, ...]) -> tuple[dict[str, Any] | None, list[str]]:
    """Validate required NPZ members, embedded metadata and array shapes."""
    import json

    files = getattr(archive, "files", None)
    if files is None:
        return None, ["archive does not expose NPZ member names"]
    errors = []
    if "raster_metadata" not in files:
        return None, ["missing required raster_metadata"]
    try:
        raw = archive["raster_metadata"]
        metadata = json.loads(str(raw.item()))
    except (KeyError, ValueError, TypeError, json.JSONDecodeError, AttributeError):
        return None, ["invalid raster_metadata"]
    errors.extend(validate_metadata(metadata))
    missing = [name for name in required_arrays if name not in files]
    if missing:
        errors.append("missing arrays: " + ", ".join(missing))
    for name in required_arrays:
        if name in files:
            errors.extend(validate_raster_array(archive[name], name))
    return metadata, errors


def validate_heightmap_array(array: Any, name: str = "heightmap") -> list[str]:
    """Validate the source PNG payload before converting it to elevation values."""
    errors = validate_raster_array(array, name)
    dtype = getattr(array, "dtype", None)
    if dtype is None or str(dtype) != "uint16":
        errors.append(f"{name} dtype must be uint16")
    return errors
