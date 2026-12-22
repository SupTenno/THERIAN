#!/usr/bin/env python3
"""Validate THERIAN's Minecraft Java 1.21.11 resource-pack metadata and paths."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "resource-pack"
EXPECTED_FORMAT = [75, 0]
SAFE_PATH = re.compile(r"^[a-z0-9._/-]+$")


def strict_json_loads(raw: str):
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def reject_constant(value):
        raise ValueError(f"Invalid JSON constant: {value}")

    return json.loads(raw, object_pairs_hook=unique_object, parse_constant=reject_constant)


def is_expected_format(value) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 2
        and all(type(component) is int for component in value)
        and value == EXPECTED_FORMAT
    )


def main() -> int:
    metadata_path = PACK_ROOT / "pack.mcmeta"
    if PACK_ROOT.is_symlink() or not PACK_ROOT.is_dir():
        print("Resource-pack root must be an existing, non-symlink directory")
        return 1
    if not metadata_path.is_file() or metadata_path.is_symlink():
        print("Missing or unsafe resource-pack/pack.mcmeta")
        return 1

    try:
        metadata = strict_json_loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"Invalid pack.mcmeta JSON: {exc}")
        return 1

    if not isinstance(metadata, dict):
        print("pack.mcmeta root must be a JSON object")
        return 1

    pack = metadata.get("pack")
    if not isinstance(pack, dict):
        print("pack.mcmeta must contain a pack object")
        return 1

    description = pack.get("description")
    if not isinstance(description, str) or not description.strip():
        print("pack.description must be a non-empty string")
        return 1

    if not is_expected_format(pack.get("min_format")):
        print(f"min_format must be {EXPECTED_FORMAT}, got {pack.get('min_format')!r}")
        return 1
    if not is_expected_format(pack.get("max_format")):
        print(f"max_format must be {EXPECTED_FORMAT}, got {pack.get('max_format')!r}")
        return 1
    if "supported_formats" in pack:
        print("supported_formats must not be set for this single-version pack")
        return 1

    assets_root = PACK_ROOT / "assets"
    namespace_root = assets_root / "therian"
    if assets_root.is_symlink():
        print("Symbolic links are not allowed for resource-pack/assets")
        return 1
    if namespace_root.is_symlink():
        print("Symbolic links are not allowed for resource-pack/assets/therian")
        return 1
    if not namespace_root.is_dir():
        print("Missing assets/therian namespace directory")
        return 1

    invalid_paths = []
    invalid_json = []
    for path in assets_root.rglob("*"):
        if path.is_symlink():
            invalid_paths.append(path.relative_to(assets_root).as_posix() + " (symbolic link)")
            continue
        if not path.is_file() or path.name == ".gitkeep":
            continue
        relative = path.relative_to(assets_root).as_posix()
        if not SAFE_PATH.fullmatch(relative):
            invalid_paths.append(relative)
        if path.suffix.lower() in {".json", ".mcmeta"}:
            try:
                strict_json_loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                invalid_json.append(f"{relative}: {exc}")

    if invalid_paths:
        print("Invalid resource paths (use lowercase ASCII, digits, '.', '_' or '-'): ")
        print("\n".join(invalid_paths))
        return 1
    if invalid_json:
        print("Invalid JSON resource files:")
        print("\n".join(invalid_json))
        return 1

    real_assets = [
        path for path in assets_root.rglob("*")
        if path.is_file() and not path.is_symlink() and path.name != ".gitkeep"
    ]
    print("Resource-pack metadata valid for Minecraft Java 1.21.11 (format 75.0).")
    if not real_assets:
        print("WARNING: no actual resource assets yet; this is not publishable as a finished pack.")
    else:
        print(f"Resource asset files checked: {len(real_assets)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
