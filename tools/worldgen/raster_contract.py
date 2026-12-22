"""Shared raster-grid contract for THERIAN LOCAL_XZ world-generation data.

This module defines indexing semantics only. It does not define Minecraft world
origin/scale or convert local coordinates to block coordinates.
"""
from __future__ import annotations

from typing import Any
import math
import hashlib
from pathlib import Path
import platform
from importlib.metadata import PackageNotFoundError, version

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


def metadata_json(source_heightmap_sha256: str | None = None) -> str:
    """Serialize raster metadata and optional exact source-heightmap fingerprint."""
    import json
    metadata = canonical_metadata()
    if source_heightmap_sha256 is not None:
        metadata["source_heightmap_sha256"] = source_heightmap_sha256
    return json.dumps(metadata, sort_keys=True, separators=(",", ":"))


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


def sha256_file(path: str | Path) -> str:
    """Return the SHA-256 digest of a source file's exact bytes."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_source_fingerprint(metadata: Any, expected_sha256: str) -> list[str]:
    """Require the archive's recorded source heightmap hash to match the reader input."""
    if not isinstance(metadata, dict):
        return ["raster metadata must be an object"]
    actual = metadata.get("source_heightmap_sha256")
    if not isinstance(actual, str) or len(actual) != 64:
        return ["missing or invalid source_heightmap_sha256"]
    try:
        int(actual, 16)
    except ValueError:
        return ["source_heightmap_sha256 must be a hexadecimal SHA-256 digest"]
    if actual.lower() != expected_sha256.lower():
        return ["source heightmap fingerprint does not match natural-layer archive"]
    return []


def runtime_fingerprint() -> dict[str, Any]:
    """Return exact interpreter and numerical/image dependency versions."""
    packages = {}
    for package in ("numpy", "scipy", "Pillow"):
        try:
            packages[package] = version(package)
        except PackageNotFoundError as exc:
            raise RuntimeError(f"Required generation package is not installed: {package}") from exc
    return {"python": platform.python_version(), "packages": packages}


def build_generation_manifest(source_files: dict[str, str | Path], parameters: dict[str, Any]) -> dict[str, Any]:
    """Build deterministic provenance from input hashes, parameters and runtime."""
    import json

    sources = {name: sha256_file(path) for name, path in sorted(source_files.items())}
    payload = {
        "schema_version": 1,
        "grid": canonical_metadata(),
        "sources": sources,
        "parameters": parameters,
        "runtime": runtime_fingerprint(),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {**payload, "manifest_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest()}


def validate_generation_manifest(
    manifest: Any,
    expected_sources: dict[str, str | Path] | None = None,
    expected_parameters: dict[str, Any] | None = None,
    expected_runtime: bool = False,
) -> list[str]:
    """Validate manifest structure, self-hash, and optional current source inputs."""
    import json

    if not isinstance(manifest, dict):
        return ["generation manifest must be an object"]
    required = {"schema_version", "grid", "sources", "parameters", "runtime", "manifest_sha256"}
    missing = sorted(required - set(manifest))
    if missing:
        return ["generation manifest missing fields: " + ", ".join(missing)]
    if manifest["schema_version"] != 1:
        return ["unsupported generation manifest schema_version"]
    if manifest["grid"] != canonical_metadata():
        return ["generation manifest grid does not match canonical raster contract"]
    if not isinstance(manifest["sources"], dict) or not isinstance(manifest["parameters"], dict):
        return ["generation manifest sources and parameters must be objects"]
    runtime = manifest["runtime"]
    if (not isinstance(runtime, dict) or not isinstance(runtime.get("python"), str)
            or not runtime["python"] or not isinstance(runtime.get("packages"), dict)
            or set(runtime["packages"]) != {"numpy", "scipy", "Pillow"}
            or any(not isinstance(value, str) or not value for value in runtime["packages"].values())):
        return ["generation manifest runtime fingerprint is missing or invalid"]
    payload = {key: manifest[key] for key in ("schema_version", "grid", "sources", "parameters", "runtime")}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if manifest["manifest_sha256"] != digest:
        return ["generation manifest self-hash mismatch"]
    if expected_sources is not None:
        expected = {name: sha256_file(path) for name, path in sorted(expected_sources.items())}
        if manifest["sources"] != expected:
            return ["generation manifest source files do not match current inputs"]
    if expected_parameters is not None and manifest["parameters"] != expected_parameters:
        return ["generation manifest parameters do not match current configuration"]
    return []


def generation_manifest_from_archive(archive: Any) -> tuple[dict[str, Any] | None, list[str]]:
    """Read and self-validate the generation manifest stored in an NPZ archive."""
    import json

    files = getattr(archive, "files", None)
    if files is None or "generation_manifest" not in files:
        return None, ["missing required generation_manifest"]
    try:
        manifest = json.loads(str(archive["generation_manifest"].item()))
    except (KeyError, ValueError, TypeError, json.JSONDecodeError, AttributeError):
        return None, ["invalid generation_manifest"]
    errors = validate_generation_manifest(manifest)
    return manifest, errors
