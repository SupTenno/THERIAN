#!/usr/bin/env python3
"""Build a deterministic Minecraft Java 1.21.11 THERIAN resource-pack ZIP."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "resource-pack"
EXPECTED_FORMAT = [75, 0]
SAFE_PATH = re.compile(r"^[a-z0-9._/-]+$")


def collect_pack_files(pack_root: Path) -> list[tuple[Path, str]]:
    metadata_path = pack_root / "pack.mcmeta"
    if not metadata_path.is_file() or metadata_path.is_symlink():
        raise ValueError("Missing or unsafe resource-pack/pack.mcmeta")

    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid pack.mcmeta: {exc}") from exc

    if not isinstance(metadata, dict) or not isinstance(metadata.get("pack"), dict):
        raise ValueError("pack.mcmeta must contain a pack object")
    pack = metadata["pack"]
    if not isinstance(pack.get("description"), str) or not pack["description"].strip():
        raise ValueError("pack.description must be a non-empty string")
    if pack.get("min_format") != EXPECTED_FORMAT or pack.get("max_format") != EXPECTED_FORMAT:
        raise ValueError("pack format must target exactly Minecraft Java 1.21.11 ([75, 0])")
    if "supported_formats" in pack:
        raise ValueError("supported_formats must not be set for this single-version pack")

    assets_root = pack_root / "assets"
    namespace_root = assets_root / "therian"
    # Check these roots explicitly: pathlib.rglob does not reliably descend into
    # a symlinked directory, so checking only its yielded children is insufficient.
    if assets_root.is_symlink():
        raise ValueError("Symbolic links are not allowed for resource-pack/assets")
    if namespace_root.is_symlink():
        raise ValueError("Symbolic links are not allowed for resource-pack/assets/therian")
    if not namespace_root.is_dir():
        raise ValueError("Missing assets/therian namespace directory")

    files: list[tuple[Path, str]] = [(metadata_path, "pack.mcmeta")]
    asset_files = sorted(assets_root.rglob("*"), key=lambda item: item.as_posix())
    for path in asset_files:
        if path.is_symlink():
            raise ValueError(f"Symbolic links are not allowed in resource packs: {path}")
        if not path.is_file() or path.name == ".gitkeep":
            continue
        relative = path.relative_to(pack_root).as_posix()
        if not SAFE_PATH.fullmatch(relative):
            raise ValueError(f"Invalid resource path: {relative}")
        if path.suffix.lower() in {".json", ".mcmeta"}:
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                raise ValueError(f"Invalid JSON resource {relative}: {exc}") from exc
        files.append((path, relative))

    if len(files) == 1:
        raise ValueError("No actual resource assets exist; refusing to build a metadata-only ZIP")
    return files


def build_pack(pack_root: Path, output_path: Path) -> tuple[Path, str, int]:
    files = collect_pack_files(pack_root)
    output_path = output_path.resolve()
    resolved_pack_root = pack_root.resolve()
    build_root = (resolved_pack_root / "build").resolve()
    if output_path.is_relative_to(resolved_pack_root) and not output_path.is_relative_to(build_root):
        raise ValueError("Output inside resource-pack must stay under resource-pack/build")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_name(output_path.name + ".tmp")

    try:
        with zipfile.ZipFile(
            temporary_path,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=9,
        ) as archive:
            for source, archive_name in files:
                info = zipfile.ZipInfo(archive_name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                archive.writestr(info, source.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        os.replace(temporary_path, output_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()

    digest = hashlib.sha1(output_path.read_bytes()).hexdigest()
    checksum_path = output_path.with_suffix(output_path.suffix + ".sha1")
    checksum_temp = checksum_path.with_name(checksum_path.name + ".tmp")
    try:
        checksum_temp.write_text(f"{digest}  {output_path.name}\n", encoding="ascii")
        os.replace(checksum_temp, checksum_path)
    finally:
        if checksum_temp.exists():
            checksum_temp.unlink()
    return output_path, digest, len(files) - 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=PACK_ROOT / "build" / "THERIAN-1.21.11.zip",
        help="output ZIP path (default: resource-pack/build/THERIAN-1.21.11.zip)",
    )
    args = parser.parse_args()

    try:
        output, digest, asset_count = build_pack(PACK_ROOT, args.output)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print(f"Resource pack build failed: {exc}", file=sys.stderr)
        return 1

    print(f"Built {output} with {asset_count} resource asset(s).")
    print(f"SHA-1: {digest}")
    print(f"Checksum: {output.with_suffix(output.suffix + '.sha1')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
