#!/usr/bin/env python3
"""Consistent live Paper backup using RCON quiescence, a filesystem snapshot and rclone."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ops.backup.therian_backup import create_backup, prune_backups, verify_archive
from ops.monitor.therian_monitor import RconClient


class LiveBackupError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run_command(command: list[str], *, timeout: int = 120) -> str:
    if not isinstance(command, list) or not command or any(not isinstance(item, str) for item in command):
        raise LiveBackupError("Snapshot commands must be non-empty argument arrays; shell strings are forbidden")
    result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=timeout)
    return result.stdout.strip()


def _render_command(template: list[str], values: dict[str, str]) -> list[str]:
    if not isinstance(template, list) or not template:
        raise LiveBackupError("Snapshot create/remove command is missing")
    try:
        return [part.format_map(values) for part in template]
    except (KeyError, ValueError) as exc:
        raise LiveBackupError(f"Invalid snapshot command placeholder: {exc}") from exc


def _rcon_command(rcon: RconClient, command: str) -> str:
    response = rcon.command(command).strip()
    lowered = response.lower()
    if "unknown command" in lowered or "unknown or incomplete command" in lowered or "error:" in lowered:
        raise LiveBackupError(f"Paper rejected the backup control command: {command}")
    return response


def _wait_for_profile_barrier(rcon: RconClient, status_command: str, ready_marker: str,
                              timeout_seconds: int) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        response = _rcon_command(rcon, status_command)
        if ready_marker in response:
            return
        if "BACKUP_BARRIER_FAILED" in response or "BACKUP_BARRIER_INACTIVE" in response:
            raise LiveBackupError(f"THERIAN profile backup barrier failed: {response}")
        time.sleep(0.5)
    raise LiveBackupError("Timed out waiting for THERIAN profile flush barrier")


def _remote_rotation(rclone: str, remote: str, keep: int) -> dict[str, Any]:
    if keep < 1:
        raise LiveBackupError("Remote retention must keep at least one archive")
    result = subprocess.run(
        [rclone, "lsjson", remote, "--files-only"],
        check=True, capture_output=True, text=True, timeout=60,
    )
    try:
        entries = json.loads(result.stdout or "[]")
    except json.JSONDecodeError as exc:
        raise LiveBackupError("rclone returned invalid JSON while listing remote backups") from exc
    archives = []
    for entry in entries:
        name = entry.get("Path", "")
        if entry.get("IsDir") or not (name.startswith("therian-live-") and name.endswith(".zip")):
            continue
        archives.append(entry)
    archives.sort(key=lambda item: (item.get("ModTime", ""), item.get("Path", "")), reverse=True)
    obsolete = archives[keep:]
    removed = []
    for item in obsolete:
        target = remote.rstrip("/") + "/" + item["Path"]
        subprocess.run([rclone, "deletefile", target], check=True, capture_output=True, text=True, timeout=60)
        removed.append(item["Path"])
    return {"verified_name_filter_count": len(archives), "kept": [x["Path"] for x in archives[:keep]],
            "removed": removed}


def run_live_backup(config_path: Path) -> dict[str, Any]:
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise LiveBackupError(f"Cannot read live backup configuration: {exc}") from exc

    server_root = Path(config["server_root"]).expanduser().resolve(strict=True)
    snapshot_root = Path(config["snapshot_root"]).expanduser()
    local_root = Path(config["local_backup_dir"]).expanduser()
    remote = str(config["remote_destination"]).strip()
    rclone = str(config.get("rclone_binary", "rclone"))
    retention = config["retention"]
    local_keep = int(retention["local_keep"])
    remote_keep = int(retention["remote_keep"])
    if not remote or local_keep < 1 or remote_keep < 1:
        raise LiveBackupError("Remote destination and positive local/remote retention are required")

    rcon_config = config["rcon"]
    password_env = str(rcon_config.get("password_env", "THERIAN_RCON_PASSWORD"))
    password = os.environ.get(password_env)
    if not password:
        raise LiveBackupError(f"RCON password environment variable {password_env} is not set")
    rcon = RconClient(
        str(rcon_config.get("host", "127.0.0.1")),
        int(rcon_config.get("port", 25575)),
        password,
        timeout=float(rcon_config.get("timeout_seconds", 5)),
    )

    snapshot_root.mkdir(parents=True, exist_ok=True)
    local_root.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    snapshot_path = snapshot_root / f"therian-live-{timestamp}"
    archive_path = local_root / f"therian-live-{timestamp}.zip"
    values = {"server_root": str(server_root), "snapshot_path": str(snapshot_path), "timestamp": timestamp}
    snapshot_config = config["snapshot"]
    create_command = _render_command(snapshot_config["create_command"], values)
    remove_command = _render_command(snapshot_config["remove_command"], values)

    quiesced = False
    barrier_started = False
    snapshot_created = False
    errors: list[str] = []
    primary_error: Exception | None = None
    try:
        _rcon_command(rcon, "save-off")
        quiesced = True
        _rcon_command(rcon, "save-all flush")
        begin_command = str(config.get("profile_barrier_begin_command", "therian backup begin"))
        _rcon_command(rcon, begin_command)
        barrier_started = True
        _wait_for_profile_barrier(
            rcon,
            str(config.get("profile_barrier_status_command", "therian backup status")),
            str(config.get("profile_barrier_ready_marker", "BACKUP_BARRIER_READY")),
            int(config.get("profile_barrier_timeout_seconds", 30)),
        )
        if snapshot_path.exists() or snapshot_path.is_symlink():
            raise LiveBackupError(f"Snapshot destination already exists: {snapshot_path}")
        _run_command(create_command, timeout=int(snapshot_config.get("timeout_seconds", 180)))
        if not snapshot_path.is_dir() or snapshot_path.is_symlink():
            raise LiveBackupError("Snapshot provider did not create a normal directory at snapshot_path")
        verify_command = _render_command(snapshot_config["verify_command"], values)
        verification_output = _run_command(
            verify_command, timeout=int(snapshot_config.get("timeout_seconds", 180))
        )
        expected_marker = str(snapshot_config.get("verify_output_contains", "")).strip()
        if not expected_marker or expected_marker not in verification_output:
            raise LiveBackupError("Filesystem snapshot did not pass its configured read-only verification")
        snapshot_created = True
    except Exception as exc:
        primary_error = exc
    finally:
        if barrier_started:
            try:
                _rcon_command(rcon, str(config.get("profile_barrier_end_command", "therian backup end")))
            except Exception as exc:
                errors.append(f"Could not release THERIAN profile barrier: {exc}")
        if quiesced:
            try:
                _rcon_command(rcon, "save-on")
            except Exception as exc:
                errors.append(f"Could not re-enable Paper autosave: {exc}")

    if primary_error is not None or errors:
        if snapshot_path.exists() and not snapshot_path.is_symlink():
            try:
                _run_command(remove_command, timeout=int(snapshot_config.get("timeout_seconds", 180)))
            except Exception as cleanup_error:
                errors.append(f"Could not remove incomplete snapshot: {cleanup_error}")
        details = ([str(primary_error)] if primary_error is not None else []) + errors
        raise LiveBackupError("; ".join(details)) from primary_error
    if not snapshot_created:
        if snapshot_path.exists() and not snapshot_path.is_symlink():
            _run_command(remove_command, timeout=int(snapshot_config.get("timeout_seconds", 180)))
        raise LiveBackupError("Snapshot was not created; backup aborted")

    try:
        manifest = create_backup(snapshot_path, archive_path, [], server_stopped=False, snapshot_verified=True)
        verified = verify_archive(archive_path)
        if verified.get("file_count") != manifest.get("file_count"):
            raise LiveBackupError("Backup verification file count does not match the created manifest")
        archive_sha256 = _sha256(archive_path)
        remote_archive = remote.rstrip("/") + "/" + archive_path.name
        subprocess.run(
            [rclone, "copyto", str(archive_path), remote_archive],
            check=True, capture_output=True, text=True, timeout=int(config.get("upload_timeout_seconds", 1800)),
        )
        # Download the uploaded object and verify the exact bytes, not only the upload exit code.
        with tempfile.TemporaryDirectory(prefix="therian-remote-verify-") as temporary:
            downloaded = Path(temporary) / archive_path.name
            subprocess.run(
                [rclone, "copyto", remote_archive, str(downloaded)],
                check=True, capture_output=True, text=True,
                timeout=int(config.get("upload_timeout_seconds", 1800)),
            )
            verify_archive(downloaded)
            if _sha256(downloaded) != archive_sha256:
                raise LiveBackupError("Downloaded remote archive SHA-256 does not match the local verified archive")
        local_rotation = prune_backups(local_root, local_keep, apply=True)
        remote_rotation = _remote_rotation(rclone, remote, remote_keep)
        return {
            "archive": archive_path.name,
            "files": manifest["file_count"],
            "sha256": archive_sha256,
            "remote": remote_archive,
            "local_rotation": local_rotation,
            "remote_rotation": remote_rotation,
        }
    finally:
        if snapshot_created:
            _run_command(remove_command, timeout=int(snapshot_config.get("timeout_seconds", 180)))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = run_live_backup(args.config)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (LiveBackupError, OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        print(f"THERIAN live backup failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
