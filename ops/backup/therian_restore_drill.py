#!/usr/bin/env python3
"""Restore the newest verified THERIAN backup and boot it as an isolated Paper staging server."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ops.backup.therian_backup import restore_backup, verify_archive


class RestoreDrillError(RuntimeError):
    pass


def latest_verified_archive(directory: Path) -> Path:
    if not directory.is_dir():
        raise RestoreDrillError(f"Backup directory does not exist: {directory}")
    candidates = sorted(directory.glob("*.zip"), key=lambda item: item.stat().st_mtime_ns, reverse=True)
    for candidate in candidates:
        try:
            verify_archive(candidate)
            return candidate
        except Exception:
            continue
    raise RestoreDrillError("No verified backup archive was found")


def prepare_staging_properties(path: Path, port: int) -> None:
    if not 1024 <= port <= 65535:
        raise RestoreDrillError("Staging port must be between 1024 and 65535")
    existing = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            existing[key.strip()] = value.strip()
    existing.update({
        "server-ip": "127.0.0.1",
        "server-port": str(port),
        "online-mode": "true",
        "enable-rcon": "false",
        "enable-query": "false",
        "enable-status": "false",
        "management-server-enabled": "false",
        "management-server-host": "127.0.0.1",
        "management-server-port": "0",
        "accept-transfers": "false",
        "max-players": "1",
        "motd": "THERIAN isolated restore drill",
        "spawn-protection": "0",
        "max-tick-time": "60000",
    })
    content = "\n".join(f"{key}={value}" for key, value in sorted(existing.items())) + "\n"
    temporary = path.with_name(path.name + ".restore-drill.tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def _wait_for_server(process: subprocess.Popen, log_path: Path, timeout_seconds: int) -> float:
    started = time.monotonic()
    deadline = started + timeout_seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RestoreDrillError(f"Paper exited during startup with code {process.returncode}")
        try:
            if "Done (" in log_path.read_text(encoding="utf-8", errors="replace"):
                return time.monotonic() - started
        except OSError:
            pass
        time.sleep(1)
    raise RestoreDrillError(f"Paper startup timed out after {timeout_seconds} seconds")


def run_drill(args: argparse.Namespace) -> dict:
    if not args.network_isolated:
        raise RestoreDrillError(
            "Refusing to start restored production plugin data without explicit network-isolation confirmation"
        )
    backup_dir = args.backup_dir.resolve(strict=True)
    paper_jar = args.paper_jar.resolve(strict=True)
    destination_root = args.destination_root.resolve()
    report_root = args.report_dir.resolve()
    destination_root.mkdir(parents=True, exist_ok=True)
    report_root.mkdir(parents=True, exist_ok=True)

    archive = latest_verified_archive(backup_dir)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    staging = destination_root / f"therian-restore-drill-{timestamp}"
    log_path = report_root / f"paper-restore-{timestamp}.log"
    report_path = report_root / f"restore-drill-{timestamp}.json"
    process = None
    startup_seconds = None
    status = "failed"
    failure = None
    try:
        restore_backup(archive, staging)
        eula = staging / "eula.txt"
        if not eula.is_file() or "eula=true" not in eula.read_text(encoding="utf-8", errors="replace").lower():
            raise RestoreDrillError("Restored server does not contain eula=true; refusing to accept EULA automatically")
        prepare_staging_properties(staging / "server.properties", args.port)
        shutil.copy2(paper_jar, staging / "paper.jar")
        with log_path.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                [args.java, f"-Xms{args.min_memory}", f"-Xmx{args.max_memory}", "-jar", "paper.jar", "--nogui"],
                cwd=staging,
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=subprocess.STDOUT,
                text=True,
            )
            startup_seconds = _wait_for_server(process, log_path, args.startup_timeout)
            log.flush()
            output = log_path.read_text(encoding="utf-8", errors="replace")
            missing = [name for name in args.require_plugin if f"Enabling {name} v" not in output]
            if missing:
                raise RestoreDrillError("Required plugins did not enable: " + ", ".join(missing))
            process.stdin.write("stop\n")
            process.stdin.flush()
            try:
                process.wait(timeout=90)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=15)
                raise RestoreDrillError("Paper did not stop cleanly after restore acceptance")
        status = "passed"
    except Exception as exc:
        failure = str(exc)
        if process is not None and process.poll() is None:
            try:
                process.stdin.write("stop\n")
                process.stdin.flush()
                process.wait(timeout=30)
            except Exception:
                process.kill()
                process.wait(timeout=10)
    report = {
        "status": status,
        "archive": archive.name,
        "archive_sha256": verify_archive(archive).get("archive_sha256"),
        "paper_jar": paper_jar.name,
        "paper_startup_seconds": startup_seconds,
        "required_plugins": args.require_plugin,
        "staging_directory": str(staging),
        "log": str(log_path),
        "failure": failure,
        "completed_utc": datetime.now(timezone.utc).isoformat(),
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if status == "passed" and not args.keep_staging:
        shutil.rmtree(staging)
    if status != "passed":
        raise RestoreDrillError(f"Restore drill failed; staging retained at {staging}; report: {report_path}: {failure}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup-dir", type=Path, required=True)
    parser.add_argument("--destination-root", type=Path, required=True)
    parser.add_argument("--paper-jar", type=Path, required=True)
    parser.add_argument("--report-dir", type=Path, required=True)
    parser.add_argument("--network-isolated", action="store_true",
                         help="Confirm firewall blocks production services and public outbound side effects")
    parser.add_argument("--port", type=int, default=25566)
    parser.add_argument("--java", default="java")
    parser.add_argument("--min-memory", default="1G")
    parser.add_argument("--max-memory", default="2G")
    parser.add_argument("--startup-timeout", type=int, default=180)
    parser.add_argument("--require-plugin", action="append", default=[])
    parser.add_argument("--keep-staging", action="store_true")
    args = parser.parse_args()
    try:
        report = run_drill(args)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (RestoreDrillError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"THERIAN restore drill failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
