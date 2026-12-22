#!/usr/bin/env python3
"""Validate a THERIAN world manifest and the SHA-256 of every referenced artifact."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from build_world_manifest import ARTIFACTS, sha256_file, validate_manifest


def validate_schema(manifest: dict, schema_path: Path) -> list[str]:
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
    except (OSError, json.JSONDecodeError, SchemaError) as exc:
        return [f"Cannot load a valid world manifest schema: {exc}"]

    validator = Draft202012Validator(schema)
    errors = []
    for error in sorted(validator.iter_errors(manifest), key=lambda item: str(list(item.absolute_path))):
        location = ".".join(str(part) for part in error.absolute_path) or "$"
        errors.append(f"JSON Schema violation at {location}: {error.message}")
    return errors


def validate_file(
    root: Path,
    manifest_path: Path,
    schema_path: Path | None = None,
) -> list[str]:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"Cannot read manifest: {exc}"]
    if not isinstance(manifest, dict):
        return ["Manifest root must be a JSON object"]

    schema_path = schema_path or root / "world-generation/schema/world-manifest-1.0.0.schema.json"
    errors = validate_manifest(manifest)
    errors.extend(validate_schema(manifest, schema_path))
    artifacts = manifest.get("artifacts", {})
    if isinstance(artifacts, dict):
        for name in ARTIFACTS:
            record = artifacts.get(name)
            if not isinstance(record, dict):
                continue
            path_value = record.get("path")
            if not isinstance(path_value, str) or not path_value:
                continue
            relative = Path(path_value)
            if relative.is_absolute() or ".." in relative.parts:
                errors.append(f"Artifact path escapes repository root: {name}")
                continue
            path = root / relative
            if not path.is_file():
                errors.append(f"Artifact file is missing: {name} ({relative})")
                continue
            if sha256_file(path) != record.get("sha256"):
                errors.append(f"Artifact SHA-256 mismatch: {name} ({relative})")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--manifest", type=Path, default=Path("build/worldgen/world-manifest.json"))
    parser.add_argument(
        "--schema", type=Path,
        default=Path("world-generation/schema/world-manifest-1.0.0.schema.json"),
    )
    args = parser.parse_args()

    root = args.root.resolve()
    manifest_path = args.manifest if args.manifest.is_absolute() else root / args.manifest
    schema_path = args.schema if args.schema.is_absolute() else root / args.schema
    errors = validate_file(root, manifest_path, schema_path)
    if errors:
        print(json.dumps({"valid": False, "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({"valid": True, "manifest": str(manifest_path)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
