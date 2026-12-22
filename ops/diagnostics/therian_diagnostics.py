#!/usr/bin/env python3
"""Collect a minimal, privacy-conscious host report for THERIAN support.

The collector does not read server configs, plugin data, environment variables,
logs, local interface addresses, account names or world contents. If an operator
explicitly requests a TCP probe, only that supplied target host and port are
included in the report.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import platform
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class DiagnosticsError(Exception):
    """Expected diagnostic collection error."""


def _require_path_identity(info: os.stat_result, description: str) -> tuple[int, int]:
    """Require a usable inode/file index before path-based identity comparisons."""
    inode = getattr(info, "st_ino", 0)
    if not inode:
        raise DiagnosticsError(
            f"Файловая система не предоставляет устойчивый идентификатор объекта: {description}."
        )
    return (info.st_dev, inode)


def _is_link_or_reparse_point(info: os.stat_result) -> bool:
    """Reject symbolic links and Windows reparse points, including junctions."""
    if stat.S_ISLNK(info.st_mode):
        return True
    if os.name != "nt":
        return False
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(getattr(info, "st_file_attributes", 0) & reparse_flag)


def _reject_reparse_path_components(path: Path, description: str) -> None:
    """Reject existing reparse points anywhere in a path, not only at its leaf."""
    absolute = Path(os.path.abspath(os.fspath(path.expanduser())))
    current = Path(absolute.anchor)
    components = absolute.parts[1:] if absolute.anchor else absolute.parts
    for component in components:
        current = current / component
        try:
            info = current.lstat()
        except FileNotFoundError:
            break
        except OSError as exc:
            raise DiagnosticsError(f"Не удалось проверить {description}: {exc}") from exc
        if _is_link_or_reparse_point(info):
            raise DiagnosticsError(
                f"{description} не должен проходить через ссылку или reparse point: {current}"
            )


def _java_version() -> dict[str, Any]:
    try:
        result = subprocess.run(
            ["java", "-version"],
            capture_output=True,
            text=True,
            errors="replace",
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


def _tcp_probe(host: str, port: int, timeout: float = 2.0) -> dict[str, Any]:
    """Check one explicitly selected TCP endpoint; this is not a Paper health check."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return {"state": "reachable"}
    except (socket.timeout, TimeoutError):
        return {"state": "timeout"}
    except OSError:
        return {"state": "unreachable"}


def _plugin_inventory_from_directory_descriptors(
    server_dir: Path, server_identity: tuple[int, int]
) -> list[dict[str, Any]]:
    """Inventory JAR metadata using held directory descriptors on POSIX."""
    if (
        not getattr(os, "O_DIRECTORY", 0)
        or not getattr(os, "O_NOFOLLOW", 0)
        or os.open not in os.supports_dir_fd
        or os.stat not in os.supports_dir_fd
        or os.stat not in os.supports_follow_symlinks
        or os.scandir not in os.supports_fd
    ):
        raise DiagnosticsError(
            "Эта POSIX-система не поддерживает безопасную инвентаризацию plugins "
            "через directory descriptors."
        )

    directory_flags = (
        os.O_RDONLY
        | os.O_DIRECTORY
        | os.O_NOFOLLOW
        | getattr(os, "O_CLOEXEC", 0)
    )
    server_fd = -1
    plugins_fd = -1
    try:
        try:
            server_fd = os.open(server_dir, directory_flags)
        except OSError as exc:
            raise DiagnosticsError(
                f"Не удалось безопасно открыть каталог сервера для инвентаризации: {exc}"
            ) from exc
        server_info = os.fstat(server_fd)
        if (
            _is_link_or_reparse_point(server_info)
            or not stat.S_ISDIR(server_info.st_mode)
            or (server_info.st_dev, server_info.st_ino) != server_identity
        ):
            raise DiagnosticsError(
                "Каталог сервера был заменён перед инвентаризацией plugins."
            )
        server_directory_state = (
            server_info.st_dev,
            server_info.st_ino,
            server_info.st_mtime_ns,
            server_info.st_ctime_ns,
        )

        try:
            plugins_info = os.stat(
                "plugins", dir_fd=server_fd, follow_symlinks=False
            )
        except FileNotFoundError:
            try:
                os.stat("plugins", dir_fd=server_fd, follow_symlinks=False)
            except FileNotFoundError:
                unchanged_server_info = os.fstat(server_fd)
                unchanged_server_state = (
                    unchanged_server_info.st_dev,
                    unchanged_server_info.st_ino,
                    unchanged_server_info.st_mtime_ns,
                    unchanged_server_info.st_ctime_ns,
                )
                if unchanged_server_state != server_directory_state:
                    raise DiagnosticsError(
                        "Каталог сервера изменился во время проверки отсутствующего plugins."
                    )
                return []
            except OSError as exc:
                raise DiagnosticsError(
                    f"Не удалось повторно проверить отсутствие каталога plugins: {exc}"
                ) from exc
            raise DiagnosticsError(
                "Каталог plugins появился во время инвентаризации."
            )
        except OSError as exc:
            raise DiagnosticsError(
                f"Не удалось проверить каталог plugins: {exc}"
            ) from exc

        if _is_link_or_reparse_point(plugins_info) or not stat.S_ISDIR(plugins_info.st_mode):
            raise DiagnosticsError(
                "Путь plugins должен быть обычным каталогом, не ссылкой или reparse point."
            )
        plugins_identity = (plugins_info.st_dev, plugins_info.st_ino)
        try:
            plugins_fd = os.open("plugins", directory_flags, dir_fd=server_fd)
        except OSError as exc:
            raise DiagnosticsError(
                f"Не удалось безопасно открыть каталог plugins: {exc}"
            ) from exc
        opened_plugins_info = os.fstat(plugins_fd)
        if (
            _is_link_or_reparse_point(opened_plugins_info)
            or not stat.S_ISDIR(opened_plugins_info.st_mode)
            or (opened_plugins_info.st_dev, opened_plugins_info.st_ino) != plugins_identity
        ):
            raise DiagnosticsError(
                "Каталог plugins был заменён при открытии для инвентаризации."
            )

        initial_directory_state = (
            opened_plugins_info.st_dev,
            opened_plugins_info.st_ino,
            opened_plugins_info.st_mtime_ns,
            opened_plugins_info.st_ctime_ns,
        )
        try:
            with os.scandir(plugins_fd) as entries:
                jar_names = sorted(
                    (entry.name for entry in entries if Path(entry.name).suffix.lower() == ".jar"),
                    key=str.casefold,
                )
        except OSError as exc:
            raise DiagnosticsError(f"Не удалось прочитать каталог plugins: {exc}") from exc

        snapshots: dict[str, tuple[int, int, int, int, int]] = {}
        jars: list[dict[str, Any]] = []
        for name in jar_names:
            try:
                info = os.stat(name, dir_fd=plugins_fd, follow_symlinks=False)
            except OSError as exc:
                raise DiagnosticsError(
                    f"Не удалось проверить запись в каталоге plugins: {name}: {exc}"
                ) from exc
            if _is_link_or_reparse_point(info) or not stat.S_ISREG(info.st_mode):
                raise DiagnosticsError(f"Неподдерживаемая запись в каталоге plugins: {name}")
            snapshots[name] = (
                info.st_dev,
                info.st_ino,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            )
            jars.append({"name": name, "size_bytes": info.st_size})

        for name, expected_identity in snapshots.items():
            try:
                current = os.stat(name, dir_fd=plugins_fd, follow_symlinks=False)
            except OSError as exc:
                raise DiagnosticsError(
                    f"Не удалось повторно проверить JAR во время инвентаризации: {name}: {exc}"
                ) from exc
            current_identity = (
                current.st_dev,
                current.st_ino,
                current.st_size,
                current.st_mtime_ns,
                current.st_ctime_ns,
            )
            if (
                _is_link_or_reparse_point(current)
                or not stat.S_ISREG(current.st_mode)
                or current_identity != expected_identity
            ):
                raise DiagnosticsError(f"JAR изменился во время инвентаризации: {name}")

        try:
            final_plugins_path_info = os.stat(
                "plugins", dir_fd=server_fd, follow_symlinks=False
            )
        except OSError as exc:
            raise DiagnosticsError(
                f"Не удалось повторно проверить запись каталога plugins: {exc}"
            ) from exc
        if (
            _is_link_or_reparse_point(final_plugins_path_info)
            or not stat.S_ISDIR(final_plugins_path_info.st_mode)
            or (final_plugins_path_info.st_dev, final_plugins_path_info.st_ino) != plugins_identity
        ):
            raise DiagnosticsError(
                "Каталог plugins был заменён во время инвентаризации."
            )

        final_plugins_info = os.fstat(plugins_fd)
        final_directory_state = (
            final_plugins_info.st_dev,
            final_plugins_info.st_ino,
            final_plugins_info.st_mtime_ns,
            final_plugins_info.st_ctime_ns,
        )
        if (
            _is_link_or_reparse_point(final_plugins_info)
            or not stat.S_ISDIR(final_plugins_info.st_mode)
            or final_directory_state != initial_directory_state
        ):
            raise DiagnosticsError(
                "Каталог plugins изменился во время инвентаризации."
            )
        final_server_info = os.fstat(server_fd)
        final_server_state = (
            final_server_info.st_dev,
            final_server_info.st_ino,
            final_server_info.st_mtime_ns,
            final_server_info.st_ctime_ns,
        )
        if (
            _is_link_or_reparse_point(final_server_info)
            or not stat.S_ISDIR(final_server_info.st_mode)
            or final_server_state != server_directory_state
        ):
            raise DiagnosticsError(
                "Каталог сервера изменился во время инвентаризации plugins."
            )
        return jars
    finally:
        close_error: OSError | None = None
        for descriptor in (plugins_fd, server_fd):
            if descriptor < 0:
                continue
            try:
                os.close(descriptor)
            except OSError as exc:
                if close_error is None:
                    close_error = exc
        # Attempt both closes exactly once. If inventory is already failing,
        # preserve its primary exception instead of masking it with cleanup.
        if close_error is not None and sys.exc_info()[0] is None:
            raise DiagnosticsError(
                f"Не удалось закрыть дескриптор каталога при инвентаризации plugins: {close_error}"
            ) from close_error


def collect_report(
    server_dir: Path | None = None,
    probe_host: str | None = None,
    probe_port: int | None = None,
) -> dict[str, Any]:
    if (probe_host is None) != (probe_port is None):
        raise DiagnosticsError("Для TCP-проверки нужно одновременно указать --probe-host и --probe-port.")
    if probe_host is not None:
        try:
            ipaddress.ip_address(probe_host)
        except ValueError as exc:
            raise DiagnosticsError(
                "Для TCP-проверки укажите буквальный IPv4- или IPv6-адрес; DNS-имена не поддерживаются."
            ) from exc
        if probe_port is None or not 1 <= probe_port <= 65535:
            raise DiagnosticsError("Порт TCP-проверки должен быть в диапазоне 1–65535.")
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

    if probe_host is not None and probe_port is not None:
        report["tcp_probe"] = {
            "host": probe_host,
            "port": probe_port,
            "timeout_seconds": 2.0,
            **_tcp_probe(probe_host, probe_port),
        }

    if server_dir is not None:
        candidate = server_dir.expanduser()
        _reject_reparse_path_components(candidate, "Путь каталога сервера")
        try:
            candidate_info = candidate.lstat()
        except OSError as exc:
            raise DiagnosticsError(f"Не удалось проверить каталог сервера: {exc}") from exc
        if _is_link_or_reparse_point(candidate_info) or not stat.S_ISDIR(candidate_info.st_mode):
            raise DiagnosticsError("Каталог сервера должен быть обычным каталогом, не ссылкой или reparse point.")
        candidate_identity = (
            _require_path_identity(candidate_info, "каталог сервера")
            if os.name != "posix"
            else (candidate_info.st_dev, candidate_info.st_ino)
        )
        candidate_directory_mtime_ns = candidate_info.st_mtime_ns
        try:
            resolved = candidate.resolve(strict=True)
            resolved_info = resolved.lstat()
        except OSError as exc:
            raise DiagnosticsError(f"Не удалось открыть каталог сервера: {exc}") from exc
        if (
            _is_link_or_reparse_point(resolved_info)
            or not stat.S_ISDIR(resolved_info.st_mode)
            or (resolved_info.st_dev, resolved_info.st_ino) != candidate_identity
        ):
            raise DiagnosticsError("Каталог сервера был заменён во время проверки пути.")
        try:
            usage = shutil.disk_usage(resolved)
        except OSError as exc:
            raise DiagnosticsError(f"Не удалось получить сведения о дисковом пространстве: {exc}") from exc
        report["server_storage"] = {
            "directory_accessible": True,
            "readable": os.access(resolved, os.R_OK),
            "writable": os.access(resolved, os.W_OK),
            "disk_total_bytes": usage.total,
            "disk_used_bytes": usage.used,
            "disk_free_bytes": usage.free,
        }

        if os.name == "posix":
            plugin_jars = _plugin_inventory_from_directory_descriptors(
                resolved, candidate_identity
            )
        else:
            plugins_dir = resolved / "plugins"
            _reject_reparse_path_components(plugins_dir, "Путь каталога plugins")
            plugin_jars: list[dict[str, Any]] = []
            plugin_file_snapshots: list[tuple[Path, tuple[int, int, int, int, int]]] = []
            try:
                server_inventory_info = resolved.lstat()
            except OSError as exc:
                raise DiagnosticsError(
                    f"Не удалось проверить каталог сервера перед инвентаризацией plugins: {exc}"
                ) from exc
            if (
                _is_link_or_reparse_point(server_inventory_info)
                or not stat.S_ISDIR(server_inventory_info.st_mode)
                or (server_inventory_info.st_dev, server_inventory_info.st_ino) != candidate_identity
            ):
                raise DiagnosticsError(
                    "Каталог сервера был заменён перед инвентаризацией plugins."
                )
            server_inventory_state = (
                server_inventory_info.st_dev,
                server_inventory_info.st_ino,
                server_inventory_info.st_mtime_ns,
                server_inventory_info.st_ctime_ns,
            )
            try:
                plugins_info = plugins_dir.lstat()
            except FileNotFoundError:
                plugins_info = None
            except OSError as exc:
                raise DiagnosticsError(f"Не удалось проверить каталог plugins: {exc}") from exc

            if plugins_info is not None:
                if _is_link_or_reparse_point(plugins_info) or not stat.S_ISDIR(plugins_info.st_mode):
                    raise DiagnosticsError("Путь plugins должен быть обычным каталогом, не ссылкой или reparse point.")
                plugins_identity = _require_path_identity(
                    plugins_info, "каталог plugins"
                )
                plugins_directory_mtime_ns = plugins_info.st_mtime_ns
                try:
                    for jar in sorted(plugins_dir.iterdir(), key=lambda item: item.name.casefold()):
                        if jar.suffix.lower() != ".jar":
                            continue
                        try:
                            jar_info = jar.lstat()
                        except OSError as exc:
                            raise DiagnosticsError(
                                f"Не удалось проверить запись в каталоге plugins: {jar.name}: {exc}"
                            ) from exc
                        if _is_link_or_reparse_point(jar_info) or not stat.S_ISREG(jar_info.st_mode):
                            raise DiagnosticsError(
                                f"Неподдерживаемая запись в каталоге plugins: {jar.name}"
                            )
                        jar_identity = _require_path_identity(
                            jar_info, f"JAR {jar.name}"
                        )
                        plugin_jars.append({"name": jar.name, "size_bytes": jar_info.st_size})
                        plugin_file_snapshots.append((
                            jar,
                            (
                                *jar_identity,
                                jar_info.st_size,
                                jar_info.st_mtime_ns,
                                jar_info.st_ctime_ns,
                            ),
                        ))
                    for jar, expected_identity in plugin_file_snapshots:
                        try:
                            current_jar_info = jar.lstat()
                        except OSError as exc:
                            raise DiagnosticsError(
                                f"Не удалось повторно проверить JAR во время инвентаризации: {jar.name}: {exc}"
                            ) from exc
                        current_identity = (
                            current_jar_info.st_dev,
                            current_jar_info.st_ino,
                            current_jar_info.st_size,
                            current_jar_info.st_mtime_ns,
                            current_jar_info.st_ctime_ns,
                        )
                        if (
                            _is_link_or_reparse_point(current_jar_info)
                            or not stat.S_ISREG(current_jar_info.st_mode)
                            or current_identity != expected_identity
                        ):
                            raise DiagnosticsError(f"JAR изменился во время инвентаризации: {jar.name}")
                    current_plugins_info = plugins_dir.lstat()
                except OSError as exc:
                    raise DiagnosticsError(f"Не удалось прочитать каталог plugins: {exc}") from exc
                if (
                    _is_link_or_reparse_point(current_plugins_info)
                    or not stat.S_ISDIR(current_plugins_info.st_mode)
                    or (current_plugins_info.st_dev, current_plugins_info.st_ino) != plugins_identity
                    or current_plugins_info.st_mtime_ns != plugins_directory_mtime_ns
                ):
                    raise DiagnosticsError("Каталог plugins был заменён или изменён во время инвентаризации.")
            else:
                try:
                    plugins_dir.lstat()
                except FileNotFoundError:
                    pass
                except OSError as exc:
                    raise DiagnosticsError(
                        f"Не удалось повторно проверить отсутствие каталога plugins: {exc}"
                    ) from exc
                else:
                    raise DiagnosticsError("Каталог plugins появился во время инвентаризации.")
                try:
                    current_server_inventory_info = resolved.lstat()
                except OSError as exc:
                    raise DiagnosticsError(
                        f"Не удалось повторно проверить каталог сервера после проверки plugins: {exc}"
                    ) from exc
                current_server_inventory_state = (
                    current_server_inventory_info.st_dev,
                    current_server_inventory_info.st_ino,
                    current_server_inventory_info.st_mtime_ns,
                    current_server_inventory_info.st_ctime_ns,
                )
                if (
                    _is_link_or_reparse_point(current_server_inventory_info)
                    or not stat.S_ISDIR(current_server_inventory_info.st_mode)
                    or current_server_inventory_state != server_inventory_state
                ):
                    raise DiagnosticsError(
                        "Каталог сервера изменился во время проверки отсутствующего plugins."
                    )
        try:
            current_server_info = resolved.lstat()
        except OSError as exc:
            raise DiagnosticsError(f"Не удалось повторно проверить каталог сервера: {exc}") from exc
        if (
            _is_link_or_reparse_point(current_server_info)
            or not stat.S_ISDIR(current_server_info.st_mode)
            or (current_server_info.st_dev, current_server_info.st_ino) != candidate_identity
            or current_server_info.st_mtime_ns != candidate_directory_mtime_ns
        ):
            raise DiagnosticsError("Каталог сервера был заменён или изменён во время сбора диагностики.")
        report["plugin_inventory"] = {
            "jar_count": len(plugin_jars),
            "jars": plugin_jars,
        }
    return report


def _report_temp_identity(path: Path, expected: tuple[int, int]) -> None:
    try:
        info = path.lstat()
    except OSError as exc:
        raise DiagnosticsError(f"Временный диагностический отчёт недоступен: {path}: {exc}") from exc
    if (
        _is_link_or_reparse_point(info)
        or not stat.S_ISREG(info.st_mode)
        or (info.st_dev, info.st_ino) != expected
    ):
        raise DiagnosticsError(
            f"Временный диагностический отчёт был заменён; посторонний файл оставлен: {path}"
        )


def _remove_owned_report_temp(path: Path, expected: tuple[int, int]) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise DiagnosticsError(f"Не удалось проверить временный отчёт перед очисткой: {path}: {exc}") from exc
    if (
        _is_link_or_reparse_point(info)
        or not stat.S_ISREG(info.st_mode)
        or (info.st_dev, info.st_ino) != expected
    ):
        raise DiagnosticsError(
            f"Временный путь отчёта заменён; посторонний объект оставлен без изменений: {path}"
        )
    try:
        path.unlink()
    except OSError as exc:
        raise DiagnosticsError(f"Не удалось удалить временный отчёт: {path}: {exc}") from exc


def _report_entry_identity_at(
    name: str, directory_fd: int, expected: tuple[int, int]
) -> os.stat_result:
    try:
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    except OSError as exc:
        raise DiagnosticsError(
            f"Временный отчёт недоступен в открытом каталоге: {exc}"
        ) from exc
    if (
        _is_link_or_reparse_point(info)
        or not stat.S_ISREG(info.st_mode)
        or (info.st_dev, info.st_ino) != expected
    ):
        raise DiagnosticsError(
            "Временный отчёт не ссылается на проверенный JSON в открытом каталоге."
        )
    return info


def _remove_owned_report_temp_at(
    name: str, directory_fd: int, expected: tuple[int, int]
) -> None:
    try:
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise DiagnosticsError(
            f"Не удалось проверить временный отчёт в открытом каталоге: {exc}"
        ) from exc
    if (
        _is_link_or_reparse_point(info)
        or not stat.S_ISREG(info.st_mode)
        or (info.st_dev, info.st_ino) != expected
    ):
        raise DiagnosticsError(
            "Временная запись отчёта заменена; посторонний файл оставлен без изменений."
        )
    try:
        os.unlink(name, dir_fd=directory_fd)
    except OSError as exc:
        raise DiagnosticsError(
            f"Не удалось удалить временный отчёт из открытого каталога: {exc}"
        ) from exc


def _fsync_report_parent_directory(
    directory: Path,
    expected_identity: tuple[int, int],
    *,
    directory_fd: int | None = None,
) -> None:
    """Persist the published entry and newly created parent directories on POSIX."""
    if os.name != "posix":
        return
    if (
        not getattr(os, "O_DIRECTORY", 0)
        or not getattr(os, "O_NOFOLLOW", 0)
        or os.open not in os.supports_dir_fd
    ):
        raise DiagnosticsError(
            "POSIX-система не поддерживает безопасный fsync каталога публикации."
        )
    flags = (
        os.O_RDONLY
        | os.O_DIRECTORY
        | os.O_NOFOLLOW
        | getattr(os, "O_CLOEXEC", 0)
    )
    current_fd = -1
    try:
        current_fd = os.dup(directory_fd) if directory_fd is not None else os.open(directory, flags)
        current_info = os.fstat(current_fd)
        if (
            _is_link_or_reparse_point(current_info)
            or not stat.S_ISDIR(current_info.st_mode)
            or (current_info.st_dev, current_info.st_ino) != expected_identity
        ):
            raise DiagnosticsError(
                f"Каталог диагностического отчёта был заменён перед fsync: {directory}"
            )

        # Sync the directory containing the new hard link and walk upwards
        # using only held descriptors. This also persists parent entries for
        # directories created by mkdir(parents=True). Stop at filesystem root
        # or a mount boundary; the mounted directory itself has been synced.
        while True:
            os.fsync(current_fd)
            parent_fd = -1
            try:
                parent_fd = os.open("..", flags, dir_fd=current_fd)
                parent_info = os.fstat(parent_fd)
                if (
                    _is_link_or_reparse_point(parent_info)
                    or not stat.S_ISDIR(parent_info.st_mode)
                ):
                    raise DiagnosticsError(
                        f"Не удалось безопасно проверить родительский каталог диагностического отчёта: {directory}"
                    )
                if (
                    (parent_info.st_dev, parent_info.st_ino)
                    == (current_info.st_dev, current_info.st_ino)
                    or parent_info.st_dev != current_info.st_dev
                ):
                    closing_parent_fd = parent_fd
                    parent_fd = -1
                    os.close(closing_parent_fd)
                    break
                previous_fd = current_fd
                current_fd = -1
                os.close(previous_fd)
                current_fd = parent_fd
                parent_fd = -1
                current_info = parent_info
            finally:
                if parent_fd >= 0:
                    try:
                        os.close(parent_fd)
                    except OSError:
                        pass
    except OSError as exc:
        raise DiagnosticsError(
            f"Не удалось синхронизировать каталог диагностического отчёта и его родительские каталоги: "
            f"{directory}: {exc}"
        ) from exc
    finally:
        if current_fd >= 0:
            try:
                os.close(current_fd)
            except OSError:
                pass


def write_report(report: dict[str, Any], output: Path) -> Path:
    output = output.expanduser()
    _reject_reparse_path_components(output, "Путь диагностического отчёта")
    try:
        output_info = output.lstat()
    except FileNotFoundError:
        output_info = None
    except OSError as exc:
        raise DiagnosticsError(f"Не удалось проверить путь отчёта: {exc}") from exc
    if output_info is not None:
        if _is_link_or_reparse_point(output_info):
            raise DiagnosticsError(f"Файл отчёта не должен быть ссылкой или reparse point: {output}")
        raise DiagnosticsError(f"Файл отчёта уже существует: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        output_parent_info = output.parent.lstat()
    except OSError as exc:
        raise DiagnosticsError(
            f"Не удалось проверить каталог публикации диагностического отчёта: {exc}"
        ) from exc
    if (
        _is_link_or_reparse_point(output_parent_info)
        or not stat.S_ISDIR(output_parent_info.st_mode)
    ):
        raise DiagnosticsError(
            "Каталог публикации диагностического отчёта должен быть обычным каталогом."
        )
    output_parent_identity = _require_path_identity(output_parent_info, "каталог публикации диагностического отчёта")

    fd, temp_name = tempfile.mkstemp(
        prefix=f".{output.name}.", suffix=".tmp", dir=output.parent
    )
    temp_path = Path(temp_name)
    temp_identity: tuple[int, int] | None = None
    output_parent_fd = -1
    published = False
    published_verified = False
    publication_durable = os.name != "posix"
    try:
        if os.name == "posix":
            required_dir_fd_apis = (os.open, os.stat, os.link, os.unlink)
            if (
                not getattr(os, "O_DIRECTORY", 0)
                or not getattr(os, "O_NOFOLLOW", 0)
                or any(api not in os.supports_dir_fd for api in required_dir_fd_apis)
            ):
                raise DiagnosticsError(
                    "POSIX-система не поддерживает descriptor-relative публикацию отчёта."
                )
            directory_flags = (
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
                | getattr(os, "O_CLOEXEC", 0)
            )
            output_parent_fd = os.open(output.parent, directory_flags)
            opened_parent_info = os.fstat(output_parent_fd)
            if (
                _is_link_or_reparse_point(opened_parent_info)
                or not stat.S_ISDIR(opened_parent_info.st_mode)
                or (opened_parent_info.st_dev, opened_parent_info.st_ino) != output_parent_identity
            ):
                raise DiagnosticsError(
                    "Каталог отчёта был заменён до открытия безопасного дескриптора."
                )
        temp_info = os.fstat(fd)
        temp_identity = _require_path_identity(temp_info, "временный диагностический отчёт")
        if output_parent_fd >= 0:
            _report_entry_identity_at(temp_path.name, output_parent_fd, temp_identity)
        stream = os.fdopen(fd, "w", encoding="utf-8")
        fd = -1
        with stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        _report_temp_identity(temp_path, temp_identity)
        if output_parent_fd >= 0:
            _report_entry_identity_at(temp_path.name, output_parent_fd, temp_identity)
        try:
            # The final path becomes visible only after the JSON has been written and fsynced.
            if output_parent_fd >= 0:
                os.link(
                    temp_path.name, output.name,
                    src_dir_fd=output_parent_fd, dst_dir_fd=output_parent_fd,
                    follow_symlinks=False,
                )
            else:
                os.link(temp_path, output)
        except FileExistsError as exc:
            raise DiagnosticsError(f"Файл отчёта уже существует: {output}") from exc
        published = True
        try:
            final_info = (
                os.stat(output.name, dir_fd=output_parent_fd, follow_symlinks=False)
                if output_parent_fd >= 0 else output.lstat()
            )
        except OSError as exc:
            raise DiagnosticsError(
                f"Диагностический отчёт опубликован, но его identity не удалось проверить: "
                f"{output}. Не используйте этот файл до ручной проверки."
            ) from exc
        if (
            _is_link_or_reparse_point(final_info)
            or not stat.S_ISREG(final_info.st_mode)
            or (final_info.st_dev, final_info.st_ino) != temp_identity
        ):
            raise DiagnosticsError(
                f"Конечный путь отчёта опубликован, но не ссылается на проверенный "
                f"временный JSON: {output}. Не используйте его; временный путь "
                f"оставлен для проверки: {temp_path}"
            )
        published_verified = True
        if os.name == "posix":
            _fsync_report_parent_directory(
                output.parent, output_parent_identity,
                directory_fd=output_parent_fd if output_parent_fd >= 0 else None,
            )
        publication_durable = True
        if output_parent_fd >= 0:
            _remove_owned_report_temp_at(temp_path.name, output_parent_fd, temp_identity)
        else:
            _remove_owned_report_temp(temp_path, temp_identity)
    except BaseException as original_error:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        if temp_identity is None:
            # Without a successful fstat we cannot prove the pathname still
            # names the file created by mkstemp. Leave it for manual inspection
            # instead of risking deletion of a concurrent replacement.
            raise DiagnosticsError(
                f"Не удалось определить владельца временного отчёта; файл оставлен: "
                f"{temp_path}. Исходная ошибка: {original_error}"
            ) from original_error
        if not published:
            try:
                final_info = (
                    os.stat(output.name, dir_fd=output_parent_fd, follow_symlinks=False)
                    if output_parent_fd >= 0 else output.lstat()
                )
            except OSError:
                final_info = None
            if (
                final_info is not None
                and not _is_link_or_reparse_point(final_info)
                and stat.S_ISREG(final_info.st_mode)
                and (final_info.st_dev, final_info.st_ino) == temp_identity
            ):
                published = True
                published_verified = True
        if published and not published_verified:
            raise DiagnosticsError(
                f"Конечный путь отчёта опубликован, но не прошёл проверку identity: "
                f"{output}. Не используйте его; временный путь оставлен для проверки: "
                f"{temp_path}. Исходная ошибка: {original_error}"
            ) from original_error
        if published and not publication_durable:
            raise DiagnosticsError(
                f"Диагностический отчёт опубликован, но сохранение записи каталога "
                f"не подтверждено: {output}. Временный файл оставлен для проверки: "
                f"{temp_path}. Исходная ошибка: {original_error}"
            ) from original_error
        if published:
            try:
                if output_parent_fd >= 0:
                    _remove_owned_report_temp_at(temp_path.name, output_parent_fd, temp_identity)
                else:
                    _remove_owned_report_temp(temp_path, temp_identity)
            except DiagnosticsError as cleanup_error:
                raise DiagnosticsError(
                    f"Диагностический отчёт опубликован: {output}. "
                    f"Не удалось удалить временный файл {temp_path}: {cleanup_error}"
                ) from original_error
            raise DiagnosticsError(
                f"Диагностический отчёт опубликован: {output}. "
                f"После публикации поступило прерывание или ошибка: {original_error}"
            ) from original_error
        else:
            try:
                if output_parent_fd >= 0:
                    _remove_owned_report_temp_at(temp_path.name, output_parent_fd, temp_identity)
                else:
                    _remove_owned_report_temp(temp_path, temp_identity)
            except DiagnosticsError as cleanup_error:
                raise DiagnosticsError(
                    f"Отчёт не опубликован; временный файл не удалось безопасно удалить: "
                    f"{temp_path}: {cleanup_error}"
                ) from original_error
        raise
    finally:
        if output_parent_fd >= 0:
            closing_parent_fd = output_parent_fd
            output_parent_fd = -1
            try:
                os.close(closing_parent_fd)
            except OSError as close_error:
                if sys.exc_info()[0] is None:
                    raise DiagnosticsError(
                        f"Не удалось закрыть дескриптор каталога отчёта: {close_error}"
                    ) from close_error
    return output


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Собрать безопасный диагностический отчёт THERIAN.")
    parser.add_argument("--server-dir", type=Path, help="Каталог экземпляра сервера для проверки доступности и места на диске.")
    parser.add_argument("--probe-host", help="Адрес для одной явной TCP-проверки; без сканирования.")
    parser.add_argument("--probe-port", type=int, help="Порт TCP-проверки (1–65535).")
    parser.add_argument("--output", type=Path, help="Записать JSON в новый файл; существующий файл не перезаписывается.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = collect_report(args.server_dir, args.probe_host, args.probe_port)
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
