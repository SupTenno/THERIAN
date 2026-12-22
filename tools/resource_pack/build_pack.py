#!/usr/bin/env python3
"""Build a deterministic Minecraft Java 1.21.11 THERIAN resource-pack ZIP."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "resource-pack"
EXPECTED_FORMAT = [75, 0]
SAFE_PATH = re.compile(r"^[a-z0-9._/-]+$")


def _strict_json_loads(raw: str):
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


def _is_expected_format(value) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 2
        and all(type(component) is int for component in value)
        and value == EXPECTED_FORMAT
    )


def collect_pack_files(pack_root: Path) -> list[tuple[Path, str]]:
    if pack_root.is_symlink() or not pack_root.is_dir():
        raise ValueError("Resource-pack root must be an existing, non-symlink directory")
    metadata_path = pack_root / "pack.mcmeta"
    if not metadata_path.is_file() or metadata_path.is_symlink():
        raise ValueError("Missing or unsafe resource-pack/pack.mcmeta")

    try:
        metadata = _strict_json_loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValueError(f"Invalid pack.mcmeta: {exc}") from exc

    if not isinstance(metadata, dict) or not isinstance(metadata.get("pack"), dict):
        raise ValueError("pack.mcmeta must contain a pack object")
    pack = metadata["pack"]
    if not isinstance(pack.get("description"), str) or not pack["description"].strip():
        raise ValueError("pack.description must be a non-empty string")
    if not _is_expected_format(pack.get("min_format")) or not _is_expected_format(pack.get("max_format")):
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
                _strict_json_loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                raise ValueError(f"Invalid JSON resource {relative}: {exc}") from exc
        files.append((path, relative))

    if len(files) == 1:
        raise ValueError("No actual resource assets exist; refusing to build a metadata-only ZIP")
    return files


def _sha1_file(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_atomic_text(path: Path, content: str) -> None:
    if path.is_symlink():
        raise ValueError(f"Refusing to replace a symbolic link: {path}")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="ascii", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary_path, 0o644)
        os.replace(temporary_path, path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def build_pack(pack_root: Path, output_path: Path) -> tuple[Path, str, int]:
    if pack_root.is_symlink():
        raise ValueError("Resource-pack root must not be a symbolic link")
    files = collect_pack_files(pack_root)
    resolved_pack_root = pack_root.resolve(strict=True)

    requested_output = Path(output_path).expanduser()
    if requested_output.is_symlink():
        raise ValueError("Output path must not be a symbolic link")
    output_path = requested_output.resolve()
    if output_path.exists() and not output_path.is_file():
        raise ValueError("Output path exists and is not a regular file")

    build_directory = resolved_pack_root / "build"
    if build_directory.is_symlink():
        raise ValueError("resource-pack/build must not be a symbolic link")
    build_root = build_directory.resolve()
    if output_path.is_relative_to(resolved_pack_root) and not output_path.is_relative_to(build_root):
        raise ValueError("Output inside resource-pack must stay under resource-pack/build")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output_path.name}.", suffix=".tmp", dir=output_path.parent
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w+b") as temporary_stream:
            with zipfile.ZipFile(
                temporary_stream,
                mode="w",
                compression=zipfile.ZIP_DEFLATED,
                compresslevel=9,
            ) as archive:
                for source, archive_name in files:
                    if source.is_symlink() or not source.is_file():
                        raise ValueError(f"Resource changed to an unsafe file during build: {source}")
                    info = zipfile.ZipInfo(archive_name, date_time=(1980, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    info.file_size = source.stat().st_size
                    with source.open("rb") as source_stream:
                        with archive.open(
                            info, mode="w", force_zip64=info.file_size > zipfile.ZIP64_LIMIT
                        ) as archive_stream:
                            shutil.copyfileobj(source_stream, archive_stream, length=1024 * 1024)
        os.chmod(temporary_path, 0o644)
        os.replace(temporary_path, output_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()

    digest = _sha1_file(output_path)
    checksum_path = output_path.with_suffix(output_path.suffix + ".sha1")
    _write_atomic_text(checksum_path, f"{digest}  {output_path.name}\n")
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
