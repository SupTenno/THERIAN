#!/usr/bin/env python3
"""Collect a minimal, privacy-conscious host report for THERIAN support.

The collector does not read server configs, plugin data, environment variables,
logs, IP addresses, account names or world contents.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class DiagnosticsError(Exception):
    """Expected diagnostic collection error."""


def _java_version() -> dict[str, Any]:
    try:
        result = subprocess.run(
            ["java", "-version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except FileNotFoundError:
        return {"available": False, "version_lines": []}
    except (OSError, subprocess.TimeoutExpired):
        return {"available": None, "version_lines": []}

    output = (result.stderr or result.stdout or "").splitlines()
    # Java version output is informational; retain only a few short lines.
    lines = [line.strip()[:200] for line in output[:3] if line.strip()]
    return {"available": result.returncode == 0, "version_lines": lines}


def collect_report(server_dir: Path | None = None) -> dict[str, Any]:
    report: dict[str, Any] = {
        "schema_version": 1,
        "collected_utc": datetime.now(timezone.utc).isoformat(),
        "host": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python_version": platform.python_version(),
            "logical_cpu_count": os.cpu_count(),
            "java": _java_version(),
        },
    }

    if server_dir is not None:
        candidate = server_dir.expanduser()
        if candidate.is_symlink():
            raise DiagnosticsError("Каталог сервера не должен быть символической ссылкой.")
        try:
            resolved = candidate.resolve(strict=True)
        except OSError as exc:
            raise DiagnosticsError(f"Не удалось открыть каталог сервера: {exc}") from exc
        if not resolved.is_dir():
            raise DiagnosticsError("Указанный путь не является каталогом.")
        usage = shutil.disk_usage(resolved)
        report["server_storage"] = {
            "directory_accessible": True,
            "readable": os.access(resolved, os.R_OK),
            "writable": os.access(resolved, os.W_OK),
            "disk_total_bytes": usage.total,
            "disk_used_bytes": usage.used,
            "disk_free_bytes": usage.free,
        }

        plugins_dir = resolved / "plugins"
        if plugins_dir.is_symlink():
            raise DiagnosticsError("Каталог plugins не должен быть символической ссылкой.")
        plugin_jars: list[dict[str, Any]] = []
        if plugins_dir.exists():
            if not plugins_dir.is_dir():
                raise DiagnosticsError("Путь plugins существует, но не является каталогом.")
            try:
                for jar in sorted(plugins_dir.iterdir(), key=lambda item: item.name.casefold()):
                    if jar.suffix.lower() != ".jar":
                        continue
                    if jar.is_symlink() or not jar.is_file():
                        raise DiagnosticsError(f"Неподдерживаемая запись в каталоге plugins: {jar.name}")
                    plugin_jars.append({"name": jar.name, "size_bytes": jar.stat().st_size})
            except OSError as exc:
                raise DiagnosticsError(f"Не удалось прочитать каталог plugins: {exc}") from exc
        report["plugin_inventory"] = {
            "jar_count": len(plugin_jars),
            "jars": plugin_jars,
        }
    return report


def write_report(report: dict[str, Any], output: Path) -> Path:
    output = output.expanduser()
    if output.exists() or output.is_symlink():
        raise DiagnosticsError(f"Файл отчёта уже существует: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(output, flags, stat.S_IRUSR | stat.S_IWUSR)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except Exception:
        output.unlink(missing_ok=True)
        raise
    return output


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Собрать безопасный диагностический отчёт THERIAN.")
    parser.add_argument("--server-dir", type=Path, help="Каталог экземпляра сервера для проверки доступности и места на диске.")
    parser.add_argument("--output", type=Path, help="Записать JSON в новый файл; существующий файл не перезаписывается.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = collect_report(args.server_dir)
        if args.output:
            path = write_report(report, args.output)
            print(f"Диагностический отчёт сохранён: {path}")
        else:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (DiagnosticsError, OSError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
