#!/usr/bin/env python3
"""Validate a THERIAN release manifest and optionally verify its artifacts.

This tool is read-only. It never copies, extracts, modifies, or deletes release files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import stat
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any


class ManifestError(ValueError):
    """Raised when a manifest or its referenced artifacts are invalid."""


TOP_LEVEL_KEYS = {
    "schema_version", "release_id", "created_utc", "source", "runtime",
    "artifacts", "plugins", "resource_pack", "config_changes",
    "data_migrations", "rollback",
}
ARTIFACT_KEYS = {"name", "version", "sha256"}
PLACEHOLDER_PREFIXES = ("REPLACE_", "TODO_", "CHANGEME")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
COMMIT_RE = re.compile(r"^[0-9a-fA-F]{40}(?:[0-9a-fA-F]{24})?$")
RELEASE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{3}$")
WINDOWS_INVALID_FILENAME_CHARACTERS = frozenset('<>:"|?*')
WINDOWS_RESERVED_DEVICE_NAMES = {
    "CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
} | {
    f"{prefix}{number}"
    for prefix in ("COM", "LPT")
    for number in (*range(1, 10), "¹", "²", "³")
}


def _object(value: Any, where: str, keys: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ManifestError(f"{where} must be an object")
    missing = keys - value.keys()
    extra = value.keys() - keys
    if missing:
        raise ManifestError(f"{where} is missing keys: {', '.join(sorted(missing))}")
    if extra:
        raise ManifestError(f"{where} has unexpected keys: {', '.join(sorted(extra))}")
    return value


def _string(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"{where} must be a non-empty string")
    if value != value.strip():
        raise ManifestError(f"{where} must not contain surrounding whitespace")
    upper = value.upper()
    if any(upper.startswith(prefix) for prefix in PLACEHOLDER_PREFIXES):
        raise ManifestError(f"{where} still contains a placeholder")
    return value


def _boolean(value: Any, where: str) -> None:
    if not isinstance(value, bool):
        raise ManifestError(f"{where} must be a boolean")


def _safe_relative_artifact_name(name: str, where: str) -> PurePosixPath:
    if "\\" in name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise ManifestError(f"{where} must be a relative POSIX path")
    # PurePosixPath normalizes repeated separators and "." before exposing
    # .parts, so validate the raw components first rather than relying on it.
    raw_parts = name.split("/")
    if any(part in ("", ".", "..") for part in raw_parts):
        raise ManifestError(f"{where} contains an unsafe path component")

    for part in raw_parts:
        device_name = part.split(".", 1)[0].rstrip(" .").upper()
        has_control_character = any(ord(character) < 32 for character in part)
        has_invalid_character = any(
            character in WINDOWS_INVALID_FILENAME_CHARACTERS for character in part
        )
        if (
            has_control_character
            or has_invalid_character
            or part.endswith((".", " "))
            or device_name in WINDOWS_RESERVED_DEVICE_NAMES
        ):
            raise ManifestError(
                f"{where} contains a path component that is not Windows-compatible"
            )

    path = PurePosixPath(name)
    if not path.parts:
        raise ManifestError(f"{where} contains an unsafe path component")
    return path
def _artifact(value: Any, where: str) -> dict[str, str]:
    item = _object(value, where, ARTIFACT_KEYS)
    name = _string(item["name"], f"{where}.name")
    _safe_relative_artifact_name(name, f"{where}.name")
    _string(item["version"], f"{where}.version")
    digest = item["sha256"]
    if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
        raise ManifestError(f"{where}.sha256 must be 64 lowercase hexadecimal characters")
    if digest == "0" * 64:
        raise ManifestError(f"{where}.sha256 is still the zero placeholder")
    return item


def _validate_artifact_path_collisions(artifacts: list[dict[str, str]]) -> None:
    """Reject portable path collisions and file/directory prefix conflicts."""
    registered: dict[str, tuple[str, bool]] = {}
    for item in artifacts:
        name = item["name"]
        parts = name.split("/")
        for index in range(len(parts)):
            prefix = "/".join(parts[: index + 1])
            key = unicodedata.normalize("NFC", prefix).casefold()
            is_directory = index < len(parts) - 1
            previous = registered.get(key)
            if previous is None:
                registered[key] = (prefix, is_directory)
                continue

            previous_prefix, previous_is_directory = previous
            if previous_prefix != prefix:
                # Preserve the established duplicate-path error for two complete
                # artifact names that differ only by case or Unicode normalization.
                if not is_directory and not previous_is_directory:
                    raise ManifestError(f"duplicate artifact path: {name}")
                raise ManifestError(
                    f"artifact path component collides by case or Unicode normalization: {name}"
                )

            if previous_is_directory != is_directory:
                raise ManifestError(
                    f"artifact path is used as both a file and a directory: {name}"
                )
            if not is_directory:
                raise ManifestError(f"duplicate artifact path: {name}")


def _stat_identity(info: os.stat_result) -> tuple[int, int, int, int, int, int]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _sha256_stable_file(path: Path, display_name: str) -> str:
    """Hash one regular file and reject replacement or mutation during the read."""
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        before = path.stat(follow_symlinks=False)
        if not stat.S_ISREG(before.st_mode):
            raise ManifestError(f"artifact is not a regular file: {display_name}")
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ManifestError(f"cannot safely open artifact {display_name}: {exc}") from exc

    stream = None
    try:
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode) or _stat_identity(before) != _stat_identity(opened):
            raise ManifestError(f"artifact changed before hashing: {display_name}")
        stream = os.fdopen(descriptor, "rb")
        descriptor = -1
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        after = os.fstat(stream.fileno())
        stream.close()
        current = path.stat(follow_symlinks=False)
        if (
            _stat_identity(opened) != _stat_identity(after)
            or _stat_identity(after) != _stat_identity(current)
        ):
            raise ManifestError(f"artifact changed while hashing: {display_name}")
        return digest.hexdigest()
    except OSError as exc:
        raise ManifestError(f"cannot read artifact {display_name}: {exc}") from exc
    finally:
        if stream is not None and not stream.closed:
            stream.close()
        if descriptor >= 0:
            os.close(descriptor)


def validate_manifest(data: Any, artifact_root: Path | None = None) -> list[str]:
    """Validate schema-level invariants and, when given, artifact file hashes."""
    manifest = _object(data, "manifest", TOP_LEVEL_KEYS)
    if type(manifest["schema_version"]) is not int or manifest["schema_version"] != 1:
        raise ManifestError("schema_version must be integer 1")

    release_id = _string(manifest["release_id"], "release_id")
    if not RELEASE_RE.fullmatch(release_id):
        raise ManifestError("release_id must match YYYY-MM-DD_NNN")
    try:
        date.fromisoformat(release_id[:10])
    except ValueError as exc:
        raise ManifestError("release_id contains an invalid calendar date") from exc

    created = _string(manifest["created_utc"], "created_utc")
    if not created.endswith("Z"):
        raise ManifestError("created_utc must use the canonical UTC Z suffix")
    try:
        created_dt = datetime.fromisoformat(created[:-1] + "+00:00")
    except ValueError as exc:
        raise ManifestError("created_utc must be an ISO-8601 timestamp") from exc
    if created_dt.tzinfo is None or created_dt.utcoffset() != timezone.utc.utcoffset(created_dt):
        raise ManifestError("created_utc must include the UTC timezone")

    source = _object(manifest["source"], "source", {"repository", "commit"})
    repository = _string(source["repository"], "source.repository")
    if repository.count("/") != 1 or any(not part for part in repository.split("/")):
        raise ManifestError("source.repository must use owner/repository format")
    commit = source["commit"]
    if not isinstance(commit, str) or not COMMIT_RE.fullmatch(commit) or set(commit) == {"0"}:
        raise ManifestError("source.commit must be a non-zero 40- or 64-character hexadecimal SHA")

    runtime = _object(manifest["runtime"], "runtime", {"minecraft", "paper_build", "java"})
    if runtime["minecraft"] != "1.21.11":
        raise ManifestError("runtime.minecraft must be 1.21.11")
    if runtime["java"] != "21":
        raise ManifestError("runtime.java must be the string 21")
    _string(runtime["paper_build"], "runtime.paper_build")

    if not isinstance(manifest["artifacts"], list) or not manifest["artifacts"]:
        raise ManifestError("artifacts must be a non-empty array")
    if not isinstance(manifest["plugins"], list):
        raise ManifestError("plugins must be an array")
    if not isinstance(manifest["config_changes"], list):
        raise ManifestError("config_changes must be an array")
    if not isinstance(manifest["data_migrations"], list):
        raise ManifestError("data_migrations must be an array")

    artifact_items = [
        _artifact(item, f"artifacts[{index}]")
        for index, item in enumerate(manifest["artifacts"])
    ]
    artifact_items.extend(
        _artifact(item, f"plugins[{index}]")
        for index, item in enumerate(manifest["plugins"])
    )
    if manifest["resource_pack"] is not None:
        artifact_items.append(_artifact(manifest["resource_pack"], "resource_pack"))

    _validate_artifact_path_collisions(artifact_items)

    for index, item in enumerate(manifest["config_changes"]):
        entry = _object(item, f"config_changes[{index}]", {"path", "change", "backward_compatible"})
        _string(entry["path"], f"config_changes[{index}].path")
        _string(entry["change"], f"config_changes[{index}].change")
        _boolean(entry["backward_compatible"], f"config_changes[{index}].backward_compatible")

    for index, item in enumerate(manifest["data_migrations"]):
        entry = _object(
            item, f"data_migrations[{index}]",
            {"id", "description", "reversible", "requires_data_restore_on_rollback"},
        )
        _string(entry["id"], f"data_migrations[{index}].id")
        _string(entry["description"], f"data_migrations[{index}].description")
        _boolean(entry["reversible"], f"data_migrations[{index}].reversible")
        _boolean(entry["requires_data_restore_on_rollback"], f"data_migrations[{index}].requires_data_restore_on_rollback")

    rollback = _object(manifest["rollback"], "rollback", {"previous_release_id", "requires_data_restore", "notes"})
    previous_id = _string(rollback["previous_release_id"], "rollback.previous_release_id")
    if previous_id.upper() == "PREVIOUS_RELEASE_ID":
        raise ManifestError("rollback.previous_release_id still contains a placeholder")
    _boolean(rollback["requires_data_restore"], "rollback.requires_data_restore")
    if not isinstance(rollback["notes"], str):
        raise ManifestError("rollback.notes must be a string")

    if artifact_root is None:
        return []

    root = Path(artifact_root)
    if root.is_symlink() or not root.is_dir():
        raise ManifestError("artifact root must be an existing, non-symlink directory")
    root_real = root.resolve(strict=True)
    verified: list[str] = []
    for item in artifact_items:
        relative = _safe_relative_artifact_name(item["name"], "artifact.name")
        candidate = root
        for part in relative.parts:
            candidate = candidate / part
            if candidate.is_symlink():
                raise ManifestError(f"artifact path contains a symbolic link: {item['name']}")
        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(root_real)
        except (OSError, ValueError) as exc:
            raise ManifestError(f"artifact is missing or escapes artifact root: {item['name']}") from exc
        if not resolved.is_file():
            raise ManifestError(f"artifact is not a regular file: {item['name']}")
        actual = _sha256_stable_file(resolved, item["name"])
        if actual != item["sha256"]:
            raise ManifestError(f"SHA-256 mismatch for {item['name']}")
        verified.append(item["name"])
    return verified


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ManifestError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def load_manifest(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as stream:
            return json.load(
                stream,
                object_pairs_hook=_reject_duplicate_keys,
                parse_constant=lambda value: (_ for _ in ()).throw(ManifestError(f"invalid JSON numeric constant: {value}")),
            )
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ManifestError(f"cannot read manifest: {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="release-manifest.json")
    parser.add_argument("--artifact-root", type=Path, help="directory containing the release files named in the manifest")
    parser.add_argument("--structure-only", action="store_true", help="validate manifest fields without checking artifact files")
    args = parser.parse_args(argv)
    if args.structure_only and args.artifact_root is not None:
        parser.error("--structure-only and --artifact-root cannot be used together")
    if not args.structure_only and args.artifact_root is None:
        parser.error("provide --artifact-root, or explicitly choose --structure-only")

    try:
        manifest = load_manifest(args.manifest)
        verified = validate_manifest(manifest, None if args.structure_only else args.artifact_root)
    except ManifestError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.structure_only:
        print("Manifest structure is valid; artifact hashes were not checked.")
    else:
        print(f"Manifest is valid; verified {len(verified)} artifact(s).")
        for name in verified:
            print(f"  OK  {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
