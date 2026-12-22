#!/usr/bin/env python3
"""Safe offline backup, verification and restore for a stopped THERIAN server.

Only Python's standard library is used. A backup is not a live-world snapshot:
the operator must stop Paper before creating it.
"""
from __future__ import annotations

import argparse
import ctypes
import errno
from contextlib import contextmanager
import fnmatch
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import unicodedata
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterator

MANIFEST_NAME = "THERIAN_BACKUP_MANIFEST.json"
SCHEMA_VERSION = 2
MAX_MANIFEST_BYTES = 64 * 1024 * 1024
DEFAULT_EXCLUDED_DIRS = {".git", "cache", "logs", "crash-reports", "backups"}


class BackupError(Exception):
    """Expected operational error safe to show to an operator."""


def _require_path_identity(info: os.stat_result, description: str) -> tuple[int, int]:
    """Require a usable inode/file index before path-based identity comparisons."""
    inode = getattr(info, "st_ino", 0)
    if not inode:
        raise BackupError(
            f"Файловая система не предоставляет устойчивый идентификатор объекта: {description}."
        )
    return (info.st_dev, inode)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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
            # Missing leaf or parent: no later component can exist yet.
            break
        except OSError as exc:
            raise BackupError(f"Не удалось проверить {description}: {exc}") from exc
        if _is_link_or_reparse_point(info):
            raise BackupError(
                f"{description} не должен проходить через ссылку или reparse point: {current}"
            )


def _format_utc_timestamp(value: datetime) -> str:
    """Return a canonical UTC ISO timestamp ending in Z."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("UTC timestamp must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_utc_timestamp(value: Any) -> datetime:
    """Parse current canonical UTC timestamps and legacy UTC +00:00 timestamps."""
    if not isinstance(value, str):
        raise BackupError("Некорректное поле created_utc в manifest.")
    if not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)",
        value,
    ):
        raise BackupError("Поле created_utc должно иметь строгий формат UTC ISO 8601 (Z или legacy +00:00).")
    if value.endswith("Z"):
        normalized = value[:-1] + "+00:00"
    else:
        # Earlier schema v1/v2 backups used datetime.isoformat() with this suffix.
        normalized = value
    try:
        parsed = datetime.fromisoformat(normalized)
    except (ValueError, OverflowError) as exc:
        raise BackupError("Некорректное поле created_utc в manifest.") from exc
    if parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise BackupError("Поле created_utc должно обозначать UTC-время.")
    return parsed.astimezone(timezone.utc)


def _open_source_file(
    path: Path,
    expected_identity: tuple[int, int, int, int, int] | None = None,
) -> tuple[Any, os.stat_result]:
    """Open one regular source file without following a final-component symlink."""
    try:
        path_info = path.lstat()
    except OSError as exc:
        raise BackupError(f"Не удалось проверить исходный файл: {path.name}: {exc}") from exc
    if _is_link_or_reparse_point(path_info) or not stat.S_ISREG(path_info.st_mode):
        raise BackupError(f"Исходный путь должен быть обычным файлом: {path.name}")
    if expected_identity is not None and (
        path_info.st_dev,
        path_info.st_ino,
        path_info.st_size,
        path_info.st_mtime_ns,
        path_info.st_ctime_ns,
    ) != expected_identity:
        raise BackupError(f"Исходный файл был заменён после обхода дерева: {path.name}")

    flags = (
        os.O_RDONLY
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise BackupError(f"Не удалось безопасно открыть исходный файл {path.name}: {exc}") from exc
    try:
        opened_info = os.fstat(descriptor)
        if _is_link_or_reparse_point(opened_info) or not stat.S_ISREG(opened_info.st_mode):
            raise BackupError(f"Исходный путь должен быть обычным файлом: {path.name}")
        opened_identity = (
            opened_info.st_dev,
            opened_info.st_ino,
            opened_info.st_size,
            opened_info.st_mtime_ns,
            opened_info.st_ctime_ns,
        )
        if (
            path_info.st_dev != opened_info.st_dev
            or (path_info.st_ino and opened_info.st_ino and path_info.st_ino != opened_info.st_ino)
            or (expected_identity is not None and opened_identity != expected_identity)
        ):
            raise BackupError(f"Исходный файл изменился во время открытия: {path.name}")
        stream = os.fdopen(descriptor, "rb")
        descriptor = -1
        return stream, opened_info
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _close_descriptors_once(descriptors: tuple[int, ...]) -> OSError | None:
    """Attempt each owned descriptor close once and return the first cleanup error."""
    close_error: OSError | None = None
    seen: set[int] = set()
    for descriptor in descriptors:
        if descriptor < 0 or descriptor in seen:
            continue
        seen.add(descriptor)
        try:
            os.close(descriptor)
        except OSError as exc:
            if close_error is None:
                close_error = exc
    return close_error


def _open_source_file_from_root(
    source: Path,
    source_identity: tuple[int, int],
    relative: str,
    directory_identities: dict[str, tuple[int, int]],
    expected_file_identity: tuple[int, int, int, int, int],
) -> tuple[Any, os.stat_result]:
    """Open a source file through verified parent directory descriptors on POSIX."""
    safe_path = _safe_relative_path(relative)
    if os.name != "posix":
        return _open_source_file(
            source.joinpath(*safe_path.parts), expected_file_identity
        )
    if (
        not getattr(os, "O_DIRECTORY", 0)
        or not getattr(os, "O_NOFOLLOW", 0)
        or os.open not in os.supports_dir_fd
    ):
        raise BackupError(
            "Эта POSIX-система не поддерживает безопасное чтение исходных файлов "
            "через directory descriptors; резервное копирование отменено."
        )

    directory_flags = (
        os.O_RDONLY
        | os.O_DIRECTORY
        | os.O_NOFOLLOW
        | getattr(os, "O_CLOEXEC", 0)
    )
    file_flags = (
        os.O_RDONLY
        | os.O_NOFOLLOW
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )
    root_fd = -1
    current_fd = -1
    file_fd = -1
    stream = None
    try:
        root_fd = os.open(source, directory_flags)
        current_fd = root_fd
        root_info = os.fstat(root_fd)
        if (
            _is_link_or_reparse_point(root_info)
            or not stat.S_ISDIR(root_info.st_mode)
            or (root_info.st_dev, root_info.st_ino) != source_identity
        ):
            raise BackupError("Корневой каталог исходного сервера был заменён перед чтением файла.")

        parent_parts = safe_path.parts[:-1]
        relative_parts: list[str] = []
        for part in parent_parts:
            relative_parts.append(part)
            directory_relative = "/".join(relative_parts)
            expected_directory = directory_identities.get(directory_relative)
            if expected_directory is None:
                raise BackupError(
                    f"Каталог не был зарегистрирован при обходе исходного дерева: "
                    f"{directory_relative}"
                )
            child_fd = -1
            try:
                child_fd = os.open(part, directory_flags, dir_fd=current_fd)
                child_info = os.fstat(child_fd)
                if (
                    _is_link_or_reparse_point(child_info)
                    or not stat.S_ISDIR(child_info.st_mode)
                    or (child_info.st_dev, child_info.st_ino) != expected_directory
                ):
                    raise BackupError(
                        f"Каталог исходного сервера был заменён перед чтением файла: "
                        f"{directory_relative}"
                    )
                previous_fd = current_fd
                current_fd = child_fd
                child_fd = -1
                if previous_fd != root_fd:
                    os.close(previous_fd)
            finally:
                if child_fd >= 0:
                    os.close(child_fd)

        try:
            file_fd = os.open(safe_path.name, file_flags, dir_fd=current_fd)
        except OSError as exc:
            raise BackupError(
                f"Не удалось безопасно открыть исходный файл {relative}: {exc}"
            ) from exc
        opened_info = os.fstat(file_fd)
        opened_identity = (
            opened_info.st_dev,
            opened_info.st_ino,
            opened_info.st_size,
            opened_info.st_mtime_ns,
            opened_info.st_ctime_ns,
        )
        if (
            _is_link_or_reparse_point(opened_info)
            or not stat.S_ISREG(opened_info.st_mode)
            or opened_identity != expected_file_identity
        ):
            raise BackupError(
                f"Исходный файл был заменён после обхода дерева: {relative}"
            )
        stream = os.fdopen(file_fd, "rb")
        file_fd = -1
        return stream, opened_info
    except OSError as exc:
        raise BackupError(
            f"Не удалось безопасно пройти исходный путь {relative}: {exc}"
        ) from exc
    finally:
        close_error = _close_descriptors_once((file_fd, current_fd, root_fd))
        if close_error is not None and sys.exc_info()[0] is None:
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass
            raise BackupError(
                f"Не удалось закрыть дескрипторы исходного файла {relative}: "
                f"{close_error}"
            ) from close_error


def _source_directory_info_from_root(
    source: Path,
    source_identity: tuple[int, int],
    relative: str,
    directory_identities: dict[str, tuple[int, int]],
) -> os.stat_result:
    """Read directory metadata from an opened directory, without following path swaps."""
    parts = () if not relative else _safe_relative_path(relative).parts
    expected_identity = (
        source_identity if not relative else directory_identities.get(relative)
    )
    if expected_identity is None:
        raise BackupError(
            f"Каталог не был зарегистрирован при обходе исходного дерева: {relative}"
        )
    if os.name != "posix":
        directory_path = source.joinpath(*parts)
        try:
            info = directory_path.lstat()
        except OSError as exc:
            raise BackupError(
                f"Не удалось проверить исходный каталог {relative or '.'}: {exc}"
            ) from exc
        if (
            _is_link_or_reparse_point(info)
            or not stat.S_ISDIR(info.st_mode)
            or (info.st_dev, info.st_ino) != expected_identity
        ):
            raise BackupError(
                f"Каталог исходного сервера был заменён перед чтением metadata: "
                f"{relative or '.'}"
            )
        return info

    if (
        not getattr(os, "O_DIRECTORY", 0)
        or not getattr(os, "O_NOFOLLOW", 0)
        or os.open not in os.supports_dir_fd
    ):
        raise BackupError(
            "Эта POSIX-система не поддерживает безопасное чтение метаданных каталогов "
            "через directory descriptors; резервное копирование отменено."
        )
    flags = (
        os.O_RDONLY
        | os.O_DIRECTORY
        | os.O_NOFOLLOW
        | getattr(os, "O_CLOEXEC", 0)
    )
    root_fd = -1
    current_fd = -1
    try:
        root_fd = os.open(source, flags)
        current_fd = root_fd
        root_info = os.fstat(root_fd)
        if (
            _is_link_or_reparse_point(root_info)
            or not stat.S_ISDIR(root_info.st_mode)
            or (root_info.st_dev, root_info.st_ino) != source_identity
        ):
            raise BackupError(
                "Корневой каталог исходного сервера был заменён перед чтением metadata."
            )
        relative_parts: list[str] = []
        for part in parts:
            relative_parts.append(part)
            directory_relative = "/".join(relative_parts)
            expected = directory_identities.get(directory_relative)
            if expected is None:
                raise BackupError(
                    f"Каталог не был зарегистрирован при обходе исходного дерева: "
                    f"{directory_relative}"
                )
            child_fd = -1
            try:
                try:
                    child_fd = os.open(part, flags, dir_fd=current_fd)
                except OSError as exc:
                    raise BackupError(
                        f"Не удалось безопасно открыть исходный каталог "
                        f"{directory_relative}: {exc}"
                    ) from exc
                child_info = os.fstat(child_fd)
                if (
                    _is_link_or_reparse_point(child_info)
                    or not stat.S_ISDIR(child_info.st_mode)
                    or (child_info.st_dev, child_info.st_ino) != expected
                ):
                    raise BackupError(
                        f"Каталог исходного сервера был заменён перед чтением metadata: "
                        f"{directory_relative}"
                    )
                previous_fd = current_fd
                current_fd = child_fd
                child_fd = -1
                if previous_fd != root_fd:
                    os.close(previous_fd)
            finally:
                if child_fd >= 0:
                    os.close(child_fd)
        return os.fstat(current_fd)
    except OSError as exc:
        raise BackupError(
            f"Не удалось безопасно пройти исходный путь каталога {relative or '.'}: {exc}"
        ) from exc
    finally:
        close_error = _close_descriptors_once((current_fd, root_fd))
        if close_error is not None and sys.exc_info()[0] is None:
            raise BackupError(
                f"Не удалось закрыть дескрипторы исходного каталога {relative or '.'}: "
                f"{close_error}"
            ) from close_error


def _source_metadata(info: os.stat_result) -> dict[str, int]:
    return {"mode": stat.S_IMODE(info.st_mode) & 0o777, "mtime_ns": info.st_mtime_ns}


def _hash_stream(stream: Any, output: Any | None = None, max_bytes: int | None = None) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    while chunk := stream.read(1024 * 1024):
        next_size = size + len(chunk)
        if max_bytes is not None and next_size > max_bytes:
            raise BackupError(
                f"Распакованное содержимое превышает размер из manifest: "
                f"{next_size} > {max_bytes} байт."
            )
        size = next_size
        digest.update(chunk)
        if output is not None:
            output.write(chunk)
    return size, digest.hexdigest()


def _is_excluded(relative: str, patterns: list[str]) -> bool:
    path = PurePosixPath(relative)
    # Only omit transient directories at the server root; nested plugin caches may be durable data.
    if path.parts and path.parts[0] in DEFAULT_EXCLUDED_DIRS:
        return True
    return any(fnmatch.fnmatchcase(relative, pattern) for pattern in patterns)


def _safe_relative_path(value: str) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value:
        raise BackupError(f"Недопустимый путь в архиве: {value!r}")
    raw_parts = value.split("/")
    if any(part in ("", ".", "..") for part in raw_parts):
        raise BackupError(f"Небезопасный относительный путь: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise BackupError(f"Небезопасный относительный путь: {value!r}")
    reserved_windows_names = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
        f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)
    } | {f"{prefix}{number}" for prefix in ("COM", "LPT") for number in ("¹", "²", "³")}
    invalid_windows_characters = set('<>:"|?*')
    for part in raw_parts:
        device_name = part.split(".", 1)[0].rstrip(" .").upper()
        has_control_character = any(ord(character) < 32 for character in part)
        has_invalid_character = any(character in invalid_windows_characters for character in part)
        if (
            has_control_character
            or has_invalid_character
            or part.endswith((".", " "))
            or device_name in reserved_windows_names
        ):
            raise BackupError(f"Недопустимый для Windows путь: {value!r}")
    if (
        len(raw_parts) == 1
        and unicodedata.normalize("NFC", value).casefold()
        == unicodedata.normalize("NFC", MANIFEST_NAME).casefold()
    ):
        raise BackupError("Имя manifest зарезервировано без учёта регистра и Unicode-нормализации")
    return path


def _iter_source_tree(
    source: Path, exclude: list[str]
) -> tuple[
    list[tuple[Path, str]],
    list[tuple[Path, str]],
    dict[str, tuple[int, int]],
    dict[str, tuple[int, int, int, int, int]],
]:
    files: list[tuple[Path, str]] = []
    directories: list[tuple[Path, str]] = []
    directory_identities: dict[str, tuple[int, int]] = {}
    file_identities: dict[str, tuple[int, int, int, int, int]] = {}

    def on_walk_error(error: OSError) -> None:
        raise BackupError(f"Не удалось прочитать каталог при резервном копировании: {error}") from error

    try:
        root_info = source.lstat()
    except OSError as exc:
        raise BackupError(f"Не удалось проверить корневой каталог сервера: {exc}") from exc
    if _is_link_or_reparse_point(root_info) or not stat.S_ISDIR(root_info.st_mode):
        raise BackupError("Корневой путь сервера должен быть обычным каталогом, не ссылкой или reparse point.")
    directory_identities[""] = _require_path_identity(root_info, "корневой каталог сервера")

    for root, dirs, filenames in os.walk(source, topdown=True, onerror=on_walk_error, followlinks=False):
        root_path = Path(root)
        kept_dirs: list[str] = []
        for name in sorted(dirs):
            candidate = root_path / name
            relative = candidate.relative_to(source).as_posix()
            if _is_excluded(relative, exclude):
                continue
            try:
                info = candidate.lstat()
            except OSError as exc:
                raise BackupError(f"Не удалось проверить каталог {relative}: {exc}") from exc
            if _is_link_or_reparse_point(info) or not stat.S_ISDIR(info.st_mode):
                raise BackupError(f"Ожидался обычный каталог без ссылок и reparse points: {relative}")
            directory_identities[relative] = _require_path_identity(info, f"каталог {relative}")
            directories.append((candidate, relative))
            kept_dirs.append(name)
        dirs[:] = kept_dirs
        for name in sorted(filenames):
            candidate = root_path / name
            relative = candidate.relative_to(source).as_posix()
            if _is_excluded(relative, exclude):
                continue
            try:
                info = candidate.lstat()
            except OSError as exc:
                raise BackupError(f"Не удалось проверить исходный файл {relative}: {exc}") from exc
            if _is_link_or_reparse_point(info) or not stat.S_ISREG(info.st_mode):
                raise BackupError(f"Поддерживаются только обычные файлы без ссылок и reparse points: {relative}")
            if relative == MANIFEST_NAME:
                raise BackupError(f"Имя файла зарезервировано для manifest: {relative}")
            files.append((candidate, relative))
            file_identity = _require_path_identity(info, f"файл {relative}")
            file_identities[relative] = (
                *file_identity,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            )

    # Verify that every directory visited during traversal is still the same
    # ordinary directory. This detects replacements observed during os.walk.
    for relative, expected_identity in directory_identities.items():
        directory_path = source if not relative else source.joinpath(*Path(relative).parts)
        try:
            current_info = directory_path.lstat()
        except OSError as exc:
            raise BackupError(f"Каталог изменился во время обхода: {relative or '.'}: {exc}") from exc
        if (
            _is_link_or_reparse_point(current_info)
            or not stat.S_ISDIR(current_info.st_mode)
            or (current_info.st_dev, current_info.st_ino) != expected_identity
        ):
            raise BackupError(f"Каталог был заменён во время обхода: {relative or '.'}")

    return (
        sorted(files, key=lambda item: item[1]),
        sorted(directories, key=lambda item: item[1]),
        directory_identities,
        file_identities,
    )


def _metadata(path: Path) -> dict[str, int]:
    info = path.stat(follow_symlinks=False)
    return {"mode": stat.S_IMODE(info.st_mode) & 0o777, "mtime_ns": info.st_mtime_ns}


def _apply_metadata(
    path: Path, metadata: dict[str, Any], *, descriptor: int | None = None
) -> None:
    # Set timestamps before restrictive permissions (notably read-only on Windows).
    target: Any = descriptor if descriptor is not None else path
    os.utime(target, ns=(metadata["mtime_ns"], metadata["mtime_ns"]))
    if os.name == "posix":
        if descriptor is not None:
            os.fchmod(descriptor, metadata["mode"])
        else:
            os.chmod(path, metadata["mode"])


def _make_staging_tree_writable(directory_fd: int) -> bool:
    """Preflight every nested directory and close its fd before destructive cleanup."""
    try:
        os.fchmod(directory_fd, 0o700)
    except OSError:
        # A directory that is already traversable needs no mode change. If it
        # is not traversable, scandir below fails and the preflight aborts.
        pass
    try:
        with os.scandir(directory_fd) as entries:
            child_names = [
                entry.name
                for entry in entries
                if entry.is_dir(follow_symlinks=False)
            ]
    except OSError:
        return False

    open_flags = (
        os.O_RDONLY
        | getattr(os, "O_DIRECTORY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    if not getattr(os, "O_DIRECTORY", 0) or not getattr(os, "O_NOFOLLOW", 0):
        return False
    relative_nofollow_chmod = (
        os.stat in os.supports_dir_fd
        and os.stat in os.supports_follow_symlinks
        and os.chmod in os.supports_dir_fd
        and os.chmod in os.supports_follow_symlinks
    )
    descriptors_closed = True
    for name in child_names:
        try:
            child_fd = os.open(name, open_flags, dir_fd=directory_fd)
        except PermissionError:
            # Restored metadata may have made a nested directory unreadable.
            if not relative_nofollow_chmod:
                descriptors_closed = False
                continue
            try:
                before = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                if _is_link_or_reparse_point(before) or not stat.S_ISDIR(before.st_mode):
                    descriptors_closed = False
                    continue
                expected_identity = (before.st_dev, before.st_ino)
                os.chmod(
                    name, 0o700, dir_fd=directory_fd, follow_symlinks=False
                )
                after = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                if (
                    _is_link_or_reparse_point(after)
                    or not stat.S_ISDIR(after.st_mode)
                    or (after.st_dev, after.st_ino) != expected_identity
                ):
                    descriptors_closed = False
                    continue
                child_fd = os.open(name, open_flags, dir_fd=directory_fd)
            except (OSError, NotImplementedError):
                descriptors_closed = False
                continue
        except OSError:
            descriptors_closed = False
            continue
        try:
            opened_info = os.fstat(child_fd)
            if not stat.S_ISDIR(opened_info.st_mode):
                descriptors_closed = False
            elif not _make_staging_tree_writable(child_fd):
                descriptors_closed = False
        except OSError:
            descriptors_closed = False
        finally:
            closing_child_fd = child_fd
            child_fd = -1
            close_error = _close_descriptors_once((closing_child_fd,))
            if close_error is not None:
                descriptors_closed = False
    return descriptors_closed


def _verify_staging_identity(
    path: Path, expected_identity: tuple[int, int]
) -> None:
    """Reject a staging path that no longer names the directory created by mkdtemp."""
    try:
        info = path.lstat()
    except OSError as exc:
        raise BackupError(f"Временный каталог восстановления недоступен: {path}: {exc}") from exc
    if (
        _is_link_or_reparse_point(info)
        or not stat.S_ISDIR(info.st_mode)
        or (info.st_dev, info.st_ino) != expected_identity
    ):
        raise BackupError(
            f"Временный каталог восстановления был заменён во время распаковки: {path}"
        )


def _verify_staging_path(
    staging: Path,
    expected_identity: tuple[int, int],
    relative: str,
    *,
    leaf_type: str | None = None,
) -> None:
    """Reject symlink/reparse ancestors below the owned staging root."""
    _verify_staging_identity(staging, expected_identity)
    safe_path = _safe_relative_path(relative)
    current = staging
    parts = safe_path.parts
    for index, part in enumerate(parts):
        current = current / part
        is_leaf = index == len(parts) - 1
        try:
            info = current.lstat()
        except FileNotFoundError:
            return
        except OSError as exc:
            raise BackupError(f"Не удалось проверить путь внутри staging: {current}: {exc}") from exc
        if _is_link_or_reparse_point(info):
            raise BackupError(f"Путь внутри staging заменён ссылкой или reparse point: {current}")
        if not is_leaf or leaf_type == "directory":
            if not stat.S_ISDIR(info.st_mode):
                raise BackupError(f"Компонент пути staging не является каталогом: {current}")
        elif leaf_type == "file" and not stat.S_ISREG(info.st_mode):
            raise BackupError(f"Файл внутри staging имеет неподдерживаемый тип: {current}")


def _supports_staging_directory_descriptors() -> bool:
    """Whether this POSIX runtime supports no-follow directory-relative staging I/O."""
    return (
        os.name == "posix"
        and bool(getattr(os, "O_DIRECTORY", 0))
        and bool(getattr(os, "O_NOFOLLOW", 0))
        and os.open in os.supports_dir_fd
        and os.mkdir in os.supports_dir_fd
        and os.stat in os.supports_dir_fd
        and os.stat in os.supports_follow_symlinks
        and os.utime in os.supports_fd
        and hasattr(os, "fchmod")
    )


def _open_staging_directory_fd(
    staging: Path,
    expected_identity: tuple[int, int],
    relative: str,
    *,
    create_missing: bool = False,
) -> int:
    """Open a staging directory by walking from its owned root without following links."""
    if not _supports_staging_directory_descriptors():
        raise BackupError("Безопасное открытие каталогов staging через дескрипторы недоступно.")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    current_fd = os.open(staging, flags)
    try:
        root_info = os.fstat(current_fd)
        if (
            _is_link_or_reparse_point(root_info)
            or not stat.S_ISDIR(root_info.st_mode)
            or (root_info.st_dev, root_info.st_ino) != expected_identity
        ):
            raise BackupError("Корневой каталог staging был заменён во время распаковки.")
        parts = () if not relative else _safe_relative_path(relative).parts
        for part in parts:
            child_fd = -1
            try:
                try:
                    child_fd = os.open(part, flags, dir_fd=current_fd)
                except FileNotFoundError:
                    if not create_missing:
                        raise BackupError(f"Каталог внутри staging отсутствует: {part}")
                    try:
                        os.mkdir(part, 0o700, dir_fd=current_fd)
                    except FileExistsError:
                        pass
                    try:
                        child_fd = os.open(part, flags, dir_fd=current_fd)
                    except OSError as exc:
                        raise BackupError(
                            f"Компонент пути staging был заменён или недоступен: {part}: {exc}"
                        ) from exc
                except OSError as exc:
                    raise BackupError(
                        f"Компонент пути staging был заменён или недоступен: {part}: {exc}"
                    ) from exc
                child_info = os.fstat(child_fd)
                if _is_link_or_reparse_point(child_info) or not stat.S_ISDIR(child_info.st_mode):
                    raise BackupError(f"Компонент staging не является обычным каталогом: {part}")
                previous_fd = current_fd
                current_fd = child_fd
                child_fd = -1
                # The root descriptor is no longer needed after the first
                # verified child has been opened. Transfer ownership before
                # closing so a failed close is never retried by cleanup.
                try:
                    os.close(previous_fd)
                except OSError as exc:
                    raise BackupError(
                        f"Не удалось закрыть предыдущий каталог staging: {exc}"
                    ) from exc
            finally:
                if child_fd >= 0:
                    closing_child_fd = child_fd
                    child_fd = -1
                    try:
                        os.close(closing_child_fd)
                    except OSError:
                        if sys.exc_info()[0] is None:
                            raise
        result_fd = current_fd
        current_fd = -1
        return result_fd
    except BaseException:
        if current_fd >= 0:
            closing_fd = current_fd
            current_fd = -1
            try:
                os.close(closing_fd)
            except OSError:
                # close() may have released the fd before reporting failure.
                # Do not retry or mask the primary staging error.
                pass
        raise


def _remove_directory_contents_fd(directory_fd: int) -> bool:
    """Remove entries below an already-open directory without path traversal."""
    try:
        with os.scandir(directory_fd) as entries:
            names = [entry.name for entry in entries]
    except OSError:
        return False

    directory_flags = (
        os.O_RDONLY
        | os.O_DIRECTORY
        | os.O_NOFOLLOW
        | getattr(os, "O_CLOEXEC", 0)
    )
    for name in names:
        child_fd = -1
        try:
            before = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
            if stat.S_ISDIR(before.st_mode) and not _is_link_or_reparse_point(before):
                identity = (before.st_dev, before.st_ino)
                os.chmod(name, 0o700, dir_fd=directory_fd, follow_symlinks=False)
                after_chmod = os.stat(
                    name, dir_fd=directory_fd, follow_symlinks=False
                )
                if (
                    _is_link_or_reparse_point(after_chmod)
                    or not stat.S_ISDIR(after_chmod.st_mode)
                    or (after_chmod.st_dev, after_chmod.st_ino) != identity
                ):
                    return False
                child_fd = os.open(name, directory_flags, dir_fd=directory_fd)
                opened = os.fstat(child_fd)
                if (
                    not stat.S_ISDIR(opened.st_mode)
                    or (opened.st_dev, opened.st_ino) != identity
                ):
                    return False
                if not _remove_directory_contents_fd(child_fd):
                    return False
                closing_fd = child_fd
                child_fd = -1
                close_error = _close_descriptors_once((closing_fd,))
                if close_error is not None:
                    return False
                current = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                if (
                    _is_link_or_reparse_point(current)
                    or not stat.S_ISDIR(current.st_mode)
                    or (current.st_dev, current.st_ino) != identity
                ):
                    return False
                # If the name is concurrently replaced after the identity check,
                # rmdir can remove only an empty directory entry, never recurse
                # through or delete contents from the replacement.
                os.rmdir(name, dir_fd=directory_fd)
            else:
                # unlinkat-style removal never follows a symlink or traverses a
                # replacement; it is confined to this already-open directory.
                os.unlink(name, dir_fd=directory_fd)
        except (OSError, NotImplementedError):
            return False
        finally:
            if child_fd >= 0:
                close_error = _close_descriptors_once((child_fd,))
                if close_error is not None:
                    return False
    return True


def _cleanup_staging(
    path: Path, expected_identity: tuple[int, int] | None = None
) -> bool:
    """Remove only the staging entry itself; never follow a replaced symlink."""
    try:
        initial_info = path.lstat()
    except FileNotFoundError:
        return True
    except OSError:
        return False

    # The caller may provide the identity captured immediately after mkdtemp.
    # Do not mistake a path that was already replaced for our staging tree.
    if expected_identity is not None and (
        initial_info.st_dev, initial_info.st_ino
    ) != expected_identity:
        return False

    # A staging path can be replaced between extraction and cleanup. Unlink a
    # symlink itself (including a dangling one) rather than chmod/rmtree its target.
    if _is_link_or_reparse_point(initial_info):
        try:
            if stat.S_ISDIR(initial_info.st_mode):
                path.rmdir()
            else:
                path.unlink()
        except OSError:
            return False
        return not os.path.lexists(path)
    if not stat.S_ISDIR(initial_info.st_mode):
        # The staging entry must be a directory. A regular file or special
        # object here is a replacement, not something cleanup owns.
        return False

    if os.name == "posix":
        required_dir_fd = (
            os.open in os.supports_dir_fd
            and os.stat in os.supports_dir_fd
            and os.stat in os.supports_follow_symlinks
            and os.chmod in os.supports_dir_fd
            and os.chmod in os.supports_follow_symlinks
            and os.unlink in os.supports_dir_fd
            and os.rmdir in os.supports_dir_fd
        )
        if not (
            required_dir_fd
            and getattr(os, "O_DIRECTORY", 0)
            and getattr(os, "O_NOFOLLOW", 0)
        ):
            return False
        parent_fd = -1
        directory_fd = -1
        try:
            flags = (
                os.O_RDONLY
                | os.O_DIRECTORY
                | os.O_NOFOLLOW
                | getattr(os, "O_CLOEXEC", 0)
            )
            parent_fd = os.open(path.parent, flags)
            expected = expected_identity or (
                initial_info.st_dev, initial_info.st_ino
            )
            current = os.stat(
                path.name, dir_fd=parent_fd, follow_symlinks=False
            )
            if (
                _is_link_or_reparse_point(current)
                or not stat.S_ISDIR(current.st_mode)
                or (current.st_dev, current.st_ino) != expected
            ):
                return False
            os.chmod(
                path.name, 0o700, dir_fd=parent_fd, follow_symlinks=False
            )
            after_chmod = os.stat(
                path.name, dir_fd=parent_fd, follow_symlinks=False
            )
            if (
                _is_link_or_reparse_point(after_chmod)
                or not stat.S_ISDIR(after_chmod.st_mode)
                or (after_chmod.st_dev, after_chmod.st_ino) != expected
            ):
                return False
            directory_fd = os.open(path.name, flags, dir_fd=parent_fd)
            opened = os.fstat(directory_fd)
            if (
                not stat.S_ISDIR(opened.st_mode)
                or (opened.st_dev, opened.st_ino) != expected
            ):
                return False
            # Complete a non-destructive descriptor walk first. If any child
            # cannot be opened or any descriptor cannot be closed, preserve the
            # entire tree before deleting its first entry.
            if not _make_staging_tree_writable(directory_fd):
                return False
            # The root name may have been replaced while the non-destructive
            # preflight relaxed permissions. Do not delete the opened tree if
            # it is no longer the object still named by the staging entry.
            after_preflight = os.stat(
                path.name, dir_fd=parent_fd, follow_symlinks=False
            )
            if _is_link_or_reparse_point(after_preflight):
                os.unlink(path.name, dir_fd=parent_fd)
                closing_parent_fd = parent_fd
                parent_fd = -1
                return _close_descriptors_once((closing_parent_fd,)) is None
            if (
                not stat.S_ISDIR(after_preflight.st_mode)
                or (after_preflight.st_dev, after_preflight.st_ino) != expected
            ):
                return False
            if not _remove_directory_contents_fd(directory_fd):
                return False
            closing_fd = directory_fd
            directory_fd = -1
            close_error = _close_descriptors_once((closing_fd,))
            if close_error is not None:
                return False
            final_info = os.stat(
                path.name, dir_fd=parent_fd, follow_symlinks=False
            )
            if _is_link_or_reparse_point(final_info):
                # A late symlink is removed as a directory entry only; its
                # target is never opened or traversed.
                os.unlink(path.name, dir_fd=parent_fd)
                closing_parent_fd = parent_fd
                parent_fd = -1
                return _close_descriptors_once((closing_parent_fd,)) is None
            if (
                not stat.S_ISDIR(final_info.st_mode)
                or (final_info.st_dev, final_info.st_ino) != expected
            ):
                return False
            # rmdir is descriptor-relative and non-recursive: a concurrent
            # replacement containing data is preserved rather than traversed.
            os.rmdir(path.name, dir_fd=parent_fd)
            closing_parent_fd = parent_fd
            parent_fd = -1
            if _close_descriptors_once((closing_parent_fd,)) is not None:
                return False
            return True
        except (OSError, NotImplementedError):
            return False
        finally:
            _close_descriptors_once((directory_fd, parent_fd))

    # Non-POSIX fallback remains conservative: recursive path deletion is
    # allowed only when the platform advertises symlink-attack-resistant rmtree.
    if not getattr(shutil.rmtree, "avoids_symlink_attacks", False):
        return False
    try:
        shutil.rmtree(path)
    except OSError:
        pass
    return not os.path.lexists(path)


def _verify_temporary_archive_identity(
    path: Path, expected_identity: tuple[int, int]
) -> None:
    try:
        info = path.lstat()
    except OSError as exc:
        raise BackupError(f"Временный архив исчез или стал недоступен: {path}: {exc}") from exc
    if (
        _is_link_or_reparse_point(info)
        or not stat.S_ISREG(info.st_mode)
        or (info.st_dev, info.st_ino) != expected_identity
    ):
        raise BackupError(
            f"Временный архив был заменён во время резервного копирования: {path}"
        )


def _fsync_parent_directory(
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
        raise BackupError(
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
            raise BackupError(
                f"Каталог публикации был заменён перед fsync: {directory}"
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
                    raise BackupError(
                        f"Не удалось безопасно проверить родительский каталог публикации: {directory}"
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
        raise BackupError(
            f"Не удалось синхронизировать каталог публикации и его родительские каталоги: "
            f"{directory}: {exc}"
        ) from exc
    finally:
        if current_fd >= 0:
            try:
                os.close(current_fd)
            except OSError:
                pass


def _verify_directory_entry_identity(
    name: str, directory_fd: int, expected_identity: tuple[int, int], description: str
) -> os.stat_result:
    try:
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    except OSError as exc:
        raise BackupError(f"{description} недоступен в открытом каталоге: {exc}") from exc
    if (
        _is_link_or_reparse_point(info)
        or not stat.S_ISREG(info.st_mode)
        or (info.st_dev, info.st_ino) != expected_identity
    ):
        raise BackupError(f"{description} не ссылается на проверенный временный ZIP в открытом каталоге.")
    return info


def _unlink_owned_temporary_archive_at(
    name: str, directory_fd: int, expected_identity: tuple[int, int]
) -> None:
    try:
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise BackupError(f"Не удалось проверить временный архив в открытом каталоге: {exc}") from exc
    if (
        _is_link_or_reparse_point(info)
        or not stat.S_ISREG(info.st_mode)
        or (info.st_dev, info.st_ino) != expected_identity
    ):
        raise BackupError("Временная запись была заменена; посторонний объект оставлен без изменений.")
    try:
        os.unlink(name, dir_fd=directory_fd)
    except OSError as exc:
        raise BackupError(f"Не удалось удалить временный архив из открытого каталога: {exc}") from exc


def _unlink_owned_temporary_archive(
    path: Path, expected_identity: tuple[int, int]
) -> None:
    """Unlink a temporary archive only while its directory entry is still ours."""
    try:
        current_info = path.lstat()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise BackupError(f"Не удалось проверить временный архив перед удалением: {path}: {exc}") from exc
    if (
        _is_link_or_reparse_point(current_info)
        or not stat.S_ISREG(current_info.st_mode)
        or (current_info.st_dev, current_info.st_ino) != expected_identity
    ):
        raise BackupError(
            f"Временный путь архива был заменён; посторонний объект оставлен без изменений: {path}"
        )
    try:
        path.unlink()
    except OSError as exc:
        raise BackupError(f"Не удалось удалить временный архив: {path}: {exc}") from exc


def create_backup(source: Path, output: Path, exclude: list[str], server_stopped: bool) -> dict[str, Any]:
    if sys.platform == "win32":
        raise BackupError(
            "Создание резервной копии на Windows временно отключено: "
            "публикация ZIP требует handle-relative операций с каталогом назначения."
        )
    if not server_stopped:
        raise BackupError("Остановите Paper и повторите команду с --server-stopped.")
    source = source.expanduser()
    _reject_reparse_path_components(source, "Путь исходного сервера")
    try:
        source_info = source.lstat()
    except OSError as exc:
        raise BackupError(f"Не удалось проверить каталог исходного сервера: {exc}") from exc
    if _is_link_or_reparse_point(source_info) or not stat.S_ISDIR(source_info.st_mode):
        raise BackupError("Каталог исходного сервера должен быть обычным каталогом, не ссылкой или reparse point.")
    source_identity = _require_path_identity(source_info, "исходный каталог сервера")
    try:
        source = source.resolve(strict=True)
        resolved_source_info = source.lstat()
    except OSError as exc:
        raise BackupError(f"Не удалось открыть каталог исходного сервера: {exc}") from exc
    if (
        _is_link_or_reparse_point(resolved_source_info)
        or not stat.S_ISDIR(resolved_source_info.st_mode)
        or (resolved_source_info.st_dev, resolved_source_info.st_ino) != source_identity
    ):
        raise BackupError("Каталог исходного сервера был заменён во время проверки пути.")
    output = output.expanduser()
    _reject_reparse_path_components(output, "Путь выходного архива")
    # Reject the final symlink/reparse point before resolve(), which would otherwise follow it.
    try:
        output_info = output.lstat()
    except FileNotFoundError:
        output_info = None
    except OSError as exc:
        raise BackupError(f"Не удалось проверить путь выходного архива: {exc}") from exc
    if output_info is not None and _is_link_or_reparse_point(output_info):
        raise BackupError("Путь выходного архива не должен быть ссылкой или reparse point.")
    output = output.resolve()
    if output == source or source in output.parents:
        raise BackupError("Архив должен находиться вне каталога исходного сервера.")
    if output.exists():
        raise BackupError(f"Файл уже существует, перезапись запрещена: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        output_parent_info = output.parent.lstat()
    except OSError as exc:
        raise BackupError(f"Не удалось проверить каталог публикации архива: {exc}") from exc
    if (
        _is_link_or_reparse_point(output_parent_info)
        or not stat.S_ISDIR(output_parent_info.st_mode)
    ):
        raise BackupError("Каталог публикации архива должен быть обычным каталогом.")
    output_parent_identity = _require_path_identity(output_parent_info, "каталог публикации архива")

    files, directories, directory_identities, file_identities = _iter_source_tree(source, exclude)

    def verify_source_directories(relative: str | None = None) -> None:
        if relative is None:
            identities_to_check = directory_identities.items()
        else:
            parts = Path(relative).parts
            ancestors = [""]
            for index in range(1, len(parts) + 1):
                candidate = Path(*parts[:index]).as_posix()
                if candidate in directory_identities:
                    ancestors.append(candidate)
            identities_to_check = (
                (item, directory_identities[item])
                for item in ancestors
            )
        for directory_relative, expected_identity in identities_to_check:
            directory_path = (
                source if not directory_relative
                else source.joinpath(*Path(directory_relative).parts)
            )
            try:
                current_info = directory_path.lstat()
            except OSError as exc:
                raise BackupError(
                    f"Не удалось повторно проверить каталог исходного сервера "
                    f"{directory_relative or '.'}: {exc}"
                ) from exc
            if (
                _is_link_or_reparse_point(current_info)
                or not stat.S_ISDIR(current_info.st_mode)
                or (current_info.st_dev, current_info.st_ino) != expected_identity
            ):
                raise BackupError(
                    f"Каталог исходного сервера был заменён во время резервного копирования: "
                    f"{directory_relative or '.'}"
                )

    if not files and not directories:
        raise BackupError("В исходном каталоге не найдено данных для резервного копирования.")

    manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "created_utc": _format_utc_timestamp(datetime.now(timezone.utc)),
        "source_directory_name": source.name,
        "root_metadata": _source_metadata(
            _source_directory_info_from_root(
                source, source_identity, "", directory_identities
            )
        ),
        "file_count": len(files),
        "directory_count": len(directories),
        "directories": [],
        "files": [],
    }

    fd, temp_name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    temp_path = Path(temp_name)
    temp_identity: tuple[int, int] | None = None
    output_parent_fd = -1
    published = False
    publication_durable = os.name != "posix"
    try:
        if os.name == "posix":
            required_dir_fd_apis = (os.open, os.stat, os.link, os.unlink)
            if (
                not getattr(os, "O_DIRECTORY", 0)
                or not getattr(os, "O_NOFOLLOW", 0)
                or any(api not in os.supports_dir_fd for api in required_dir_fd_apis)
            ):
                raise BackupError(
                    "POSIX-система не поддерживает descriptor-relative публикацию ZIP."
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
                raise BackupError(
                    "Каталог публикации был заменён до открытия безопасного дескриптора."
                )
        temp_info = os.fstat(fd)
        temp_identity = _require_path_identity(temp_info, "временный ZIP-архив")
        if output_parent_fd >= 0:
            _verify_directory_entry_identity(
                temp_path.name, output_parent_fd, temp_identity, "Временный ZIP-архив"
            )
        temp_stream = os.fdopen(fd, "w+b")
        fd = -1
        try:
            with zipfile.ZipFile(temp_stream, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                for directory_path, relative in directories:
                    verify_source_directories(relative)
                    metadata = _source_metadata(
                        _source_directory_info_from_root(
                            source, source_identity, relative, directory_identities
                        )
                    )
                    entry = zipfile.ZipInfo(relative + "/")
                    entry.create_system = 3
                    entry.external_attr = (stat.S_IFDIR | metadata["mode"]) << 16
                    archive.writestr(entry, b"")
                    manifest["directories"].append({"path": relative, **metadata})
                for file_path, relative in files:
                    verify_source_directories(relative)
                    source_stream, opened_info = _open_source_file_from_root(
                        source,
                        source_identity,
                        relative,
                        directory_identities,
                        file_identities[relative],
                    )
                    with source_stream:
                        metadata = _source_metadata(opened_info)
                        entry = zipfile.ZipInfo(relative)
                        entry.create_system = 3
                        entry.compress_type = zipfile.ZIP_DEFLATED
                        entry.file_size = opened_info.st_size
                        entry.external_attr = (stat.S_IFREG | metadata["mode"]) << 16
                        with archive.open(entry, "w") as archive_stream:
                            size, digest = _hash_stream(source_stream, archive_stream)
                        final_info = os.fstat(source_stream.fileno())
                        stable_before = (
                            opened_info.st_dev, opened_info.st_ino, opened_info.st_size,
                            opened_info.st_mtime_ns, opened_info.st_ctime_ns,
                        )
                        stable_after = (
                            final_info.st_dev, final_info.st_ino, final_info.st_size,
                            final_info.st_mtime_ns, final_info.st_ctime_ns,
                        )
                        if stable_before != stable_after or size != opened_info.st_size:
                            raise BackupError(f"Исходный файл изменился во время резервного копирования: {relative}")
                    manifest["files"].append({"path": relative, "size": size, "sha256": digest, **metadata})
                archive.writestr(
                    MANIFEST_NAME,
                    json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                )
            temp_stream.flush()
            os.fsync(temp_stream.fileno())
        except BaseException:
            # Keep the primary write/finalization error if closing the stream
            # also fails. The mkstemp descriptor remains the only writable handle.
            try:
                temp_stream.close()
            except BaseException:
                pass
            raise
        else:
            temp_stream.close()
        # Verify the same temporary file that mkstemp created. A path swap
        # during verification must never be accepted for publication.
        _verify_temporary_archive_identity(temp_path, temp_identity)
        verify_archive(temp_path, directory_fd=output_parent_fd if output_parent_fd >= 0 else None)
        if output_parent_fd >= 0:
            _verify_directory_entry_identity(
                temp_path.name, output_parent_fd, temp_identity, "Временный ZIP-архив"
            )
        else:
            _verify_temporary_archive_identity(temp_path, temp_identity)
        verify_source_directories()
        try:
            current_source_info = source.lstat()
        except OSError as exc:
            raise BackupError(f"Не удалось повторно проверить каталог исходного сервера: {exc}") from exc
        if (
            _is_link_or_reparse_point(current_source_info)
            or not stat.S_ISDIR(current_source_info.st_mode)
            or (current_source_info.st_dev, current_source_info.st_ino) != source_identity
        ):
            raise BackupError("Каталог исходного сервера изменился во время резервного копирования.")
        _verify_temporary_archive_identity(temp_path, temp_identity)
        if output_parent_fd >= 0:
            _verify_directory_entry_identity(
                temp_path.name, output_parent_fd, temp_identity, "Временный ZIP-архив"
            )
        # mkstemp created the archive with restrictive permissions; do not
        # chmod through the pathname, which could now refer to a replacement.
        # Hard-link publication is exclusive and will not overwrite a concurrent output.
        try:
            if output_parent_fd >= 0:
                os.link(
                    temp_path.name, output.name,
                    src_dir_fd=output_parent_fd, dst_dir_fd=output_parent_fd,
                    follow_symlinks=False,
                )
            else:
                os.link(temp_path, output)
        except FileExistsError:
            raise BackupError(f"Файл уже существует, перезапись запрещена: {output}")
        published = True
        try:
            output_info = (
                os.stat(output.name, dir_fd=output_parent_fd, follow_symlinks=False)
                if output_parent_fd >= 0 else output.lstat()
            )
        except OSError as exc:
            raise BackupError(
                f"Конечный путь архива опубликован, но его identity не удалось проверить: "
                f"{output}. Не используйте этот файл до ручной проверки."
            ) from exc
        if (
            _is_link_or_reparse_point(output_info)
            or not stat.S_ISREG(output_info.st_mode)
            or (output_info.st_dev, output_info.st_ino) != temp_identity
        ):
            raise BackupError(
                f"Конечный путь архива опубликован, но не ссылается на проверенный "
                f"временный ZIP: {output}. Не используйте этот файл; временный путь "
                f"оставлен для проверки: {temp_path}"
            )
        if os.name == "posix":
            _fsync_parent_directory(
                output.parent, output_parent_identity,
                directory_fd=output_parent_fd if output_parent_fd >= 0 else None,
            )
        publication_durable = True
        try:
            if output_parent_fd >= 0:
                _unlink_owned_temporary_archive_at(
                    temp_path.name, output_parent_fd, temp_identity
                )
            else:
                _unlink_owned_temporary_archive(temp_path, temp_identity)
        except (BackupError, OSError) as exc:
            raise BackupError(
                f"Резервная копия создана и проверена: {output}. "
                f"Не удалось безопасно удалить временный файл {temp_path.name}: {exc}"
            ) from exc
    except BaseException as original_error:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        if temp_identity is None:
            # Without a successful fstat we cannot prove that the temporary
            # pathname still refers to the file returned by mkstemp. Preserve
            # it for inspection rather than risk deleting a replacement.
            raise BackupError(
                f"Не удалось определить владельца временного архива; файл оставлен: "
                f"{temp_path}. Исходная ошибка: {original_error}"
            ) from original_error
        # The hard link may already have published the final archive even if a
        # signal arrived before the in-memory published flag was updated.
        try:
            output_info = (
                os.stat(output.name, dir_fd=output_parent_fd, follow_symlinks=False)
                if output_parent_fd >= 0 else output.lstat()
            )
        except OSError:
            output_info = None
        if (
            output_info is not None
            and not _is_link_or_reparse_point(output_info)
            and stat.S_ISREG(output_info.st_mode)
            and (output_info.st_dev, output_info.st_ino) == temp_identity
        ):
            if not publication_durable:
                raise BackupError(
                    f"Резервная копия опубликована, но сохранение записи каталога "
                    f"не подтверждено: {output}. Временный файл оставлен для проверки: "
                    f"{temp_path}. Исходная ошибка: {original_error}"
                ) from original_error
            cleanup_error = None
            try:
                if output_parent_fd >= 0:
                    _unlink_owned_temporary_archive_at(
                        temp_path.name, output_parent_fd, temp_identity
                    )
                else:
                    _unlink_owned_temporary_archive(temp_path, temp_identity)
            except (BackupError, OSError) as exc:
                cleanup_error = exc
            if cleanup_error is not None:
                raise BackupError(
                    f"Резервная копия создана и проверена: {output}. "
                    f"После публикации поступило прерывание или ошибка: {original_error}. "
                    f"Временный файл {temp_path} оставлен без изменения: {cleanup_error}"
                ) from original_error
            raise BackupError(
                f"Резервная копия создана и проверена: {output}. "
                f"После публикации поступило прерывание или ошибка: {original_error}"
            ) from original_error
        if not published:
            try:
                if output_parent_fd >= 0:
                    _unlink_owned_temporary_archive_at(
                        temp_path.name, output_parent_fd, temp_identity
                    )
                else:
                    _unlink_owned_temporary_archive(temp_path, temp_identity)
            except (BackupError, OSError) as cleanup_error:
                raise BackupError(
                    f"Резервная копия не опубликована; временный архив не удалось удалить: "
                    f"{temp_path}. Исходная ошибка: {original_error}; ошибка очистки: {cleanup_error}"
                ) from original_error
            if os.path.lexists(temp_path):
                raise BackupError(
                    f"Резервная копия не опубликована; временный архив остался на диске: "
                    f"{temp_path}. Исходная ошибка: {original_error}"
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
                    raise BackupError(
                        f"Не удалось закрыть дескриптор каталога публикации: {close_error}"
                    ) from close_error
    return manifest


def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BackupError(f"Manifest содержит повторяющийся ключ: {key}")
        result[key] = value
    return result


def _read_manifest(
    archive: zipfile.ZipFile,
) -> tuple[dict[str, Any], dict[str, zipfile.ZipInfo], dict[str, zipfile.ZipInfo | None]]:
    infos = archive.infolist()
    names = [info.filename for info in infos]
    if len(names) != len(set(names)):
        raise BackupError("Архив содержит повторяющиеся имена файлов.")
    if MANIFEST_NAME not in names:
        raise BackupError("В архиве отсутствует manifest.")
    entries = {info.filename: info for info in infos}
    manifest_info = entries[MANIFEST_NAME]
    manifest_mode = (manifest_info.external_attr >> 16) & 0xFFFF
    manifest_type = stat.S_IFMT(manifest_mode)
    if (
        manifest_info.is_dir()
        or stat.S_ISLNK(manifest_mode)
        or manifest_type not in (0, stat.S_IFREG)
    ):
        raise BackupError("Manifest должен быть обычным файлом.")
    if manifest_info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise BackupError("Manifest использует неподдерживаемый метод сжатия ZIP.")
    if manifest_info.file_size > MAX_MANIFEST_BYTES:
        raise BackupError("Manifest превышает допустимый размер.")
    try:
        # Do not trust the ZIP central-directory size as a decompression limit:
        # a malformed entry can declare a small size and expand much further.
        manifest_bytes = bytearray()
        with archive.open(manifest_info, "r") as manifest_stream:
            while True:
                remaining = MAX_MANIFEST_BYTES - len(manifest_bytes)
                chunk = manifest_stream.read(min(1024 * 1024, remaining + 1))
                if not chunk:
                    break
                manifest_bytes.extend(chunk)
                if len(manifest_bytes) > MAX_MANIFEST_BYTES:
                    raise BackupError("Manifest превышает допустимый размер после распаковки.")
        manifest = json.loads(
            bytes(manifest_bytes).decode("utf-8"),
            object_pairs_hook=_reject_duplicate_json_keys,
        )
    except BackupError:
        raise
    except (
        UnicodeDecodeError, json.JSONDecodeError, OSError, RuntimeError,
        RecursionError, EOFError, zipfile.BadZipFile, zlib.error,
    ) as exc:
        raise BackupError(f"Manifest повреждён: {exc}") from exc
    if not isinstance(manifest, dict):
        raise BackupError("Неподдерживаемая версия manifest.")
    _parse_utc_timestamp(manifest.get("created_utc"))
    schema_version = manifest.get("schema_version")
    if (
        not isinstance(schema_version, int)
        or isinstance(schema_version, bool)
        or schema_version not in (1, SCHEMA_VERSION)
    ):
        raise BackupError("Неподдерживаемая версия manifest.")
    if schema_version == 2:
        _validate_metadata(manifest.get("root_metadata", {}), "<root>")
    else:
        manifest.setdefault("directories", [])
        manifest.setdefault("directory_count", 0)

    files = manifest.get("files")
    directories = manifest.get("directories")
    if (
        not isinstance(files, list)
        or not isinstance(manifest.get("file_count"), int)
        or isinstance(manifest.get("file_count"), bool)
        or manifest.get("file_count") != len(files)
        or not isinstance(directories, list)
        or not isinstance(manifest.get("directory_count"), int)
        or isinstance(manifest.get("directory_count"), bool)
        or manifest.get("directory_count") != len(directories)
    ):
        raise BackupError("Некорректные списки файлов или каталогов в manifest.")

    expected_files: dict[str, zipfile.ZipInfo] = {}
    expected_directories: dict[str, zipfile.ZipInfo | None] = {}
    portable_names: set[str] = set()
    portable_components: dict[str, str] = {}
    for item in directories:
        if not isinstance(item, dict):
            raise BackupError("Некорректная запись каталога в manifest.")
        key = _safe_relative_path(item.get("path")).as_posix()
        archive_name = key + "/"
        _register_portable_path(key, portable_names, portable_components)
        if key in expected_directories or key in expected_files or archive_name not in entries:
            raise BackupError(f"Каталог отсутствует или повторяется в архиве: {key}")
        info = entries[archive_name]
        mode = (info.external_attr >> 16) & 0xFFFF
        file_type = stat.S_IFMT(mode)
        if (
            info.compress_type != zipfile.ZIP_STORED
            or not info.is_dir()
            or info.file_size != 0
            or stat.S_ISLNK(mode)
            or file_type not in (0, stat.S_IFDIR)
        ):
            raise BackupError(f"Неподдерживаемый тип каталога в архиве: {key}")
        if schema_version == 2:
            _validate_metadata(item, key)
        expected_directories[key] = info

    for item in files:
        if not isinstance(item, dict):
            raise BackupError("Некорректная запись файла в manifest.")
        key = _safe_relative_path(item.get("path")).as_posix()
        _register_portable_path(key, portable_names, portable_components)
        if key in expected_files or key in expected_directories or key not in entries:
            raise BackupError(f"Файл отсутствует или повторяется в архиве: {key}")
        info = entries[key]
        mode = (info.external_attr >> 16) & 0xFFFF
        file_type = stat.S_IFMT(mode)
        if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise BackupError(f"Неподдерживаемый метод сжатия ZIP: {key}")
        if stat.S_ISLNK(mode) or info.is_dir() or file_type not in (0, stat.S_IFREG):
            raise BackupError(f"Неподдерживаемый тип записи в архиве: {key}")
        if not isinstance(item.get("size"), int) or isinstance(item.get("size"), bool) or item["size"] < 0:
            raise BackupError(f"Некорректный размер файла: {key}")
        if info.file_size != item["size"]:
            raise BackupError(f"Размер в ZIP и manifest не совпадает: {key}")
        digest = item.get("sha256")
        if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest.lower()):
            raise BackupError(f"Некорректная SHA-256 запись: {key}")
        if schema_version == 2:
            _validate_metadata(item, key)
        expected_files[key] = info

    if schema_version == 1:
        inferred_directories: set[str] = set()
        for key in expected_files:
            parent = PurePosixPath(key).parent
            while parent != PurePosixPath("."):
                inferred_directories.add(parent.as_posix())
                parent = parent.parent
        expected_directories = {key: None for key in inferred_directories}
        conflicting_paths = set(expected_directories).intersection(expected_files)
        if conflicting_paths:
            conflict = sorted(conflicting_paths)[0]
            raise BackupError(f"Файл одновременно используется как каталог: {conflict}")
        expected_entries = set(expected_files) | {MANIFEST_NAME}
    else:
        all_directories = set(expected_directories)
        for key in [*expected_directories, *expected_files]:
            parent = PurePosixPath(key).parent
            while parent != PurePosixPath("."):
                if parent.as_posix() not in all_directories:
                    raise BackupError(f"В manifest отсутствует родительский каталог: {parent.as_posix()}")
                parent = parent.parent
        expected_entries = set(expected_files) | {key + "/" for key in expected_directories} | {MANIFEST_NAME}

    if set(entries) != expected_entries:
        raise BackupError("Архив содержит файлы или каталоги, не описанные в manifest.")
    return manifest, expected_files, expected_directories


def _register_portable_path(value: str, portable_names: set[str], portable_components: dict[str, str]) -> None:
    """Reject case/Unicode-normalization collisions in paths and prefixes."""
    parts = value.split("/")
    for index in range(1, len(parts) + 1):
        prefix = "/".join(parts[:index])
        folded = unicodedata.normalize("NFC", prefix).casefold()
        previous = portable_components.get(folded)
        if previous is not None and previous != prefix:
            raise BackupError(f"Путь конфликтует без учёта регистра: {value}")
        portable_components[folded] = prefix
    portable_key = unicodedata.normalize("NFC", value).casefold()
    if portable_key in portable_names:
        raise BackupError(f"Путь конфликтует без учёта регистра: {value}")
    portable_names.add(portable_key)


def _validate_metadata(item: dict[str, Any], key: str) -> None:
    if not isinstance(item, dict):
        raise BackupError(f"Некорректные метаданные: {key}")
    mode = item.get("mode")
    mtime_ns = item.get("mtime_ns")
    if not isinstance(mode, int) or isinstance(mode, bool) or not 0 <= mode <= 0o777:
        raise BackupError(f"Некорректные права доступа: {key}")
    if (
        not isinstance(mtime_ns, int)
        or isinstance(mtime_ns, bool)
        or not -(2**63) <= mtime_ns <= (2**63 - 1)
    ):
        raise BackupError(f"Некорректная временная метка: {key}")


@contextmanager
def _open_zip_archive(
    archive_path: Path, directory_fd: int | None = None
) -> Iterator[zipfile.ZipFile]:
    """Open one regular archive, optionally relative to a held directory descriptor."""
    archive_path = archive_path.expanduser()
    if directory_fd is None:
        _reject_reparse_path_components(archive_path, "Путь архива")
        path_name: str | Path = archive_path
        try:
            path_info = archive_path.lstat()
        except OSError as exc:
            raise BackupError(f"Не удалось проверить путь архива: {exc}") from exc
    else:
        path_name = archive_path.name
        if path_name in ("", ".", "..") or Path(path_name).name != path_name:
            raise BackupError("Для descriptor-relative открытия требуется имя файла без пути.")
        try:
            path_info = os.stat(
                path_name, dir_fd=directory_fd, follow_symlinks=False
            )
        except OSError as exc:
            raise BackupError(f"Не удалось проверить архив в открытом каталоге: {exc}") from exc
    if _is_link_or_reparse_point(path_info):
        raise BackupError("Архив не должен быть ссылкой или reparse point.")
    if not stat.S_ISREG(path_info.st_mode):
        raise BackupError("Путь архива должен указывать на обычный файл.")
    path_identity = _require_path_identity(path_info, "файл архива")
    flags = (
        os.O_RDONLY
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    try:
        if directory_fd is None:
            descriptor = os.open(path_name, flags)
        else:
            descriptor = os.open(path_name, flags, dir_fd=directory_fd)
    except OSError as exc:
        raise BackupError(f"Не удалось безопасно открыть архив: {exc}") from exc

    stream = None
    try:
        opened_info = os.fstat(descriptor)
        if not stat.S_ISREG(opened_info.st_mode):
            raise BackupError("Путь архива должен указывать на обычный файл.")
        opened_identity = _require_path_identity(opened_info, "открытый ZIP-архив")
        # O_NOFOLLOW is not available everywhere; compare usable pre-open path
        # identity with the opened descriptor to detect final-component swaps.
        if path_identity != opened_identity:
            raise BackupError("Файл архива изменился во время открытия.")
        stream = os.fdopen(descriptor, "rb")
        descriptor = -1
        try:
            archive = zipfile.ZipFile(stream, "r")
        except (zipfile.BadZipFile, ValueError, OSError, EOFError) as exc:
            raise BackupError(f"Некорректный ZIP-архив: {exc}") from exc

        try:
            yield archive
        finally:
            try:
                archive.close()
            finally:
                stream.close()
    except BaseException:
        # Also close the transferred descriptor if archive construction is interrupted.
        # A secondary close failure must not replace the original exception.
        if stream is not None and not stream.closed:
            try:
                stream.close()
            except BaseException:
                pass
        raise
    finally:
        if descriptor >= 0:
            os.close(descriptor)

def _verify_open_archive(archive: zipfile.ZipFile) -> dict[str, Any]:
    try:
        # Reading every listed member to EOF checks ZIP CRC; the declared size
        # is enforced before accepting the decompressed payload.
        manifest, expected, _ = _read_manifest(archive)
        manifest_items = {item["path"]: item for item in manifest["files"]}
        for relative, info in expected.items():
            item = manifest_items[relative]
            with archive.open(info, "r") as stream:
                size, digest = _hash_stream(stream, max_bytes=item["size"])
            if size != item["size"]:
                raise BackupError(f"Размер не совпадает: {relative}")
            if digest != item["sha256"].lower():
                raise BackupError(f"SHA-256 не совпадает: {relative}")
        return manifest
    except (
        zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError,
        OSError, zlib.error,
    ) as exc:
        raise BackupError(f"Не удалось проверить содержимое ZIP-архива: {exc}") from exc


def verify_archive(
    archive_path: Path, *, directory_fd: int | None = None
) -> dict[str, Any]:
    with _open_zip_archive(archive_path, directory_fd=directory_fd) as archive:
        return _verify_open_archive(archive)


def _publish_directory_noreplace(staging: Path, destination: Path) -> None:
    """Atomically publish a directory only if the destination does not exist.

    Windows os.rename has no-replace semantics. Linux uses renameat2 with
    RENAME_NOREPLACE. Unknown platforms fail closed rather than falling back
    to POSIX os.rename, which may replace an empty destination directory.
    """
    if os.name == "nt":
        os.rename(staging, destination)
        return
    if sys.platform.startswith("linux"):
        try:
            renameat2 = getattr(ctypes.CDLL(None, use_errno=True), "renameat2")
        except (AttributeError, OSError) as exc:
            raise BackupError(
                "На этой Linux-системе недоступен renameat2; безопасная публикация "
                "каталога без перезаписи не поддерживается."
            ) from exc
        renameat2.argtypes = [
            ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint
        ]
        renameat2.restype = ctypes.c_int
        result = renameat2(
            -100, os.fsencode(staging), -100, os.fsencode(destination), 1
        )
        if result != 0:
            error_number = ctypes.get_errno() or errno.EIO
            if error_number == errno.EEXIST:
                raise FileExistsError(
                    error_number, os.strerror(error_number), os.fspath(destination)
                )
            unsupported_errors = {errno.ENOSYS, errno.EINVAL}
            for error_name in ("EOPNOTSUPP", "ENOTSUP"):
                error_value = getattr(errno, error_name, None)
                if error_value is not None:
                    unsupported_errors.add(error_value)
            if error_number in unsupported_errors:
                raise BackupError(
                    "Ядро Linux или файловая система не поддерживает атомарную "
                    "публикацию каталога с RENAME_NOREPLACE. Восстановление отменено; "
                    "небезопасная замена через обычный rename не выполняется."
                ) from OSError(
                    error_number, os.strerror(error_number), os.fspath(destination)
                )
            raise OSError(error_number, os.strerror(error_number), os.fspath(destination))
        return
    raise BackupError(
        f"Безопасная атомарная публикация каталога без перезаписи "
        f"не реализована для платформы {sys.platform!r}."
    )


def restore_backup(archive_path: Path, destination: Path) -> Path:
    raw_destination = destination.expanduser()
    if raw_destination.name in ("", ".", ".."):
        raise BackupError("Укажите имя нового каталога для восстановления.")
    if raw_destination.exists() or raw_destination.is_symlink():
        raise BackupError(f"Каталог назначения уже существует или является ссылкой: {raw_destination}")
    _reject_reparse_path_components(raw_destination.parent, "Родительский каталог восстановления")
    parent = raw_destination.parent.resolve()
    destination = parent / raw_destination.name
    if destination.exists() or destination.is_symlink():
        raise BackupError(f"Каталог назначения уже существует или является ссылкой: {destination}")
    staging: Path | None = None
    staging_identity: tuple[int, int] | None = None
    try:
        # Verification and extraction share one open descriptor, so replacing
        # the archive path after validation cannot substitute different bytes.
        with _open_zip_archive(archive_path) as archive:
            manifest = _verify_open_archive(archive)
            _, expected_files, expected_directories = _read_manifest(archive)
            # Windows currently has no equivalent handle-relative staging backend.
            # Path-based lstat/reparse checks cannot close the race between checking
            # a nested component and opening it. Refuse restore until operations can
            # be anchored to verified directory handles instead of path strings.
            if sys.platform == "win32":
                raise BackupError(
                    "Безопасное восстановление на Windows временно недоступно: "
                    "защита от конкурентной подмены вложенных каталогов через "
                    "handle-relative I/O ещё не реализована. Архив проверен; "
                    "файловая система назначения не изменена."
                )
            descriptor_staging_io = _supports_staging_directory_descriptors()
            if os.name == "posix" and not descriptor_staging_io:
                raise BackupError(
                    "Эта POSIX-система не поддерживает безопасное восстановление через "
                    "относительные файловые дескрипторы; распаковка отменена."
                )
            # Delay filesystem changes until the archive, manifest and required I/O capabilities pass validation.
            parent.mkdir(parents=True, exist_ok=True)
            directory_items = {item["path"]: item for item in manifest["directories"]}
            file_items = {item["path"]: item for item in manifest["files"]}
            required_bytes = sum(item["size"] for item in file_items.values())
            free_bytes = shutil.disk_usage(parent).free
            safety_margin = min(64 * 1024 * 1024, max(1024 * 1024, required_bytes // 20))
            if required_bytes + safety_margin > free_bytes:
                raise BackupError(
                    f"Недостаточно свободного места для восстановления: "
                    f"нужно около {required_bytes + safety_margin} байт, доступно {free_bytes}."
                )
            staging = Path(tempfile.mkdtemp(prefix=f".{destination.name}.restore-", dir=parent))
            staging_info = staging.lstat()
            if _is_link_or_reparse_point(staging_info) or not stat.S_ISDIR(staging_info.st_mode):
                raise BackupError("Временный каталог восстановления имеет неподдерживаемый тип.")
            staging_identity = _require_path_identity(staging_info, "временный каталог восстановления")
            # Recheck the owned root and every existing parent component before path operations.
            for relative in sorted(expected_directories, key=lambda value: (value.count("/"), value)):
                _verify_staging_path(staging, staging_identity, relative)
                safe_path = _safe_relative_path(relative)
                directory = staging.joinpath(*safe_path.parts)
                if descriptor_staging_io:
                    directory_fd = _open_staging_directory_fd(
                        staging, staging_identity, relative, create_missing=True
                    )
                    os.close(directory_fd)
                else:
                    directory.mkdir(parents=True, exist_ok=True)
                _verify_staging_path(staging, staging_identity, relative, leaf_type="directory")
            for relative, info in expected_files.items():
                _verify_staging_path(staging, staging_identity, relative)
                safe_path = _safe_relative_path(relative)
                target = staging.joinpath(*safe_path.parts)
                item = file_items[relative]
                if descriptor_staging_io:
                    parent_relative = PurePosixPath(relative).parent.as_posix()
                    if parent_relative == ".":
                        parent_relative = ""
                    parent_fd = _open_staging_directory_fd(
                        staging, staging_identity, parent_relative, create_missing=True
                    )
                    file_fd = -1
                    try:
                        create_flags = (
                            os.O_WRONLY
                            | os.O_CREAT
                            | os.O_EXCL
                            | getattr(os, "O_BINARY", 0)
                            | getattr(os, "O_NOFOLLOW", 0)
                        )
                        file_fd = os.open(
                            safe_path.name, create_flags, 0o600, dir_fd=parent_fd
                        )
                        opened_file_info = os.fstat(file_fd)
                        if _is_link_or_reparse_point(opened_file_info) or not stat.S_ISREG(opened_file_info.st_mode):
                            raise BackupError(f"Файл staging имеет неподдерживаемый тип: {relative}")
                        with archive.open(info, "r") as source_stream:
                            duplicate_fd = os.dup(file_fd)
                            try:
                                target_stream = os.fdopen(duplicate_fd, "wb")
                            except BaseException:
                                os.close(duplicate_fd)
                                raise
                            with target_stream:
                                size, digest = _hash_stream(
                                    source_stream, target_stream, max_bytes=item["size"]
                                )
                        if "mode" in item and "mtime_ns" in item:
                            _apply_metadata(target, item, descriptor=file_fd)
                        current_file_info = os.stat(
                            safe_path.name, dir_fd=parent_fd, follow_symlinks=False
                        )
                        final_file_info = os.fstat(file_fd)
                        expected_file_identity = (opened_file_info.st_dev, opened_file_info.st_ino)
                        if (
                            _is_link_or_reparse_point(current_file_info)
                            or not stat.S_ISREG(current_file_info.st_mode)
                            or (current_file_info.st_dev, current_file_info.st_ino) != expected_file_identity
                            or (final_file_info.st_dev, final_file_info.st_ino) != expected_file_identity
                        ):
                            raise BackupError(f"Файл staging был заменён во время записи: {relative}")
                    finally:
                        close_error = _close_descriptors_once((file_fd, parent_fd))
                        if close_error is not None:
                            active_error = sys.exc_info()[1]
                            if active_error is not None:
                                raise BackupError(
                                    f"Не удалось закрыть дескрипторы staging для файла "
                                    f"{relative}: {close_error}; исходная ошибка: {active_error}"
                                ) from active_error
                            raise BackupError(
                                f"Не удалось закрыть дескрипторы staging для файла "
                                f"{relative}: {close_error}"
                            ) from close_error
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    _verify_staging_path(staging, staging_identity, relative)
                    with archive.open(info, "r") as source_stream, target.open("xb") as target_stream:
                        size, digest = _hash_stream(
                            source_stream, target_stream, max_bytes=item["size"]
                        )
                    if "mode" in item and "mtime_ns" in item:
                        _verify_staging_path(staging, staging_identity, relative, leaf_type="file")
                        _apply_metadata(target, item)
                _verify_staging_path(staging, staging_identity, relative, leaf_type="file")
                if size != item["size"] or digest != item["sha256"].lower():
                    raise BackupError(f"Проверка файла во время восстановления не пройдена: {relative}")
            # Apply directory metadata last so child creation does not alter directory mtimes.
            for relative in sorted(expected_directories, key=lambda value: (value.count("/"), value), reverse=True):
                _verify_staging_path(staging, staging_identity, relative, leaf_type="directory")
                item = directory_items.get(relative)
                if item is not None:
                    directory_path = staging.joinpath(*_safe_relative_path(relative).parts)
                    if descriptor_staging_io:
                        directory_fd = _open_staging_directory_fd(
                            staging, staging_identity, relative
                        )
                        try:
                            _apply_metadata(directory_path, item, descriptor=directory_fd)
                        finally:
                            os.close(directory_fd)
                    else:
                        _apply_metadata(directory_path, item)
            if "root_metadata" in manifest:
                _verify_staging_identity(staging, staging_identity)
                if descriptor_staging_io:
                    root_fd = _open_staging_directory_fd(staging, staging_identity, "")
                    try:
                        _apply_metadata(staging, manifest["root_metadata"], descriptor=root_fd)
                    finally:
                        os.close(root_fd)
                else:
                    _apply_metadata(staging, manifest["root_metadata"])
        if staging is None or staging_identity is None:
            raise BackupError("Не удалось подготовить временный каталог восстановления.")
        # Revalidate after metadata changes and immediately before publication.
        _verify_staging_identity(staging, staging_identity)
        # The no-replace primitive closes the race between checking the target
        # and publishing staging. A plain POSIX rename could replace an empty
        # directory created by another process in that interval.
        try:
            _publish_directory_noreplace(staging, destination)
        except FileExistsError as exc:
            raise BackupError(
                f"Каталог назначения появился во время восстановления: {destination}"
            ) from exc
    except BaseException as original_error:
        # A signal can arrive after the atomic rename has committed but before
        # Python returns from the publication call. Compare directory identity
        # so the operator is not told that a completed restore is missing.
        if staging_identity is not None:
            try:
                published_info = destination.lstat()
            except OSError:
                published_info = None
            if (
                published_info is not None
                and not _is_link_or_reparse_point(published_info)
                and stat.S_ISDIR(published_info.st_mode)
                and (published_info.st_dev, published_info.st_ino) == staging_identity
            ):
                raise BackupError(
                    f"Восстановление уже опубликовано: {destination}. "
                    f"После публикации поступило прерывание или ошибка: {original_error}"
                ) from original_error
        # KeyboardInterrupt/SystemExit must not leave a partially extracted staging tree.
        if staging is not None and (
            staging_identity is None
            or not _cleanup_staging(staging, staging_identity)
        ):
            raise BackupError(
                f"Восстановление не завершено; временный каталог не удалось удалить: "
                f"{staging}. Исходная ошибка: {original_error}"
            ) from original_error
        raise
    return destination


def _file_identity(path: Path) -> tuple[int, int, int, int, int]:
    info = path.stat(follow_symlinks=False)
    if _is_link_or_reparse_point(info) or not stat.S_ISREG(info.st_mode):
        raise BackupError(f"Ожидался обычный файл архива без ссылок и reparse points: {path.name}")
    identity = _require_path_identity(info, f"ZIP-файл {path.name}")
    return (*identity, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _file_identity_at(
    directory_fd: int, name: str
) -> tuple[int, int, int, int, int]:
    try:
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    except OSError as exc:
        raise BackupError(
            f"Не удалось проверить архив в открытом каталоге хранения: {name}: {exc}"
        ) from exc
    if _is_link_or_reparse_point(info) or not stat.S_ISREG(info.st_mode):
        raise BackupError(f"Ожидался обычный ZIP-файл без ссылок: {name}")
    identity = _require_path_identity(info, f"ZIP-файл {name}")
    return (
        *identity,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def prune_backups(directory: Path, keep: int, apply: bool = False) -> dict[str, Any]:
    if keep < 1:
        raise BackupError("Параметр --keep должен быть не меньше 1.")
    if apply and sys.platform == "win32":
        raise BackupError(
            "Безопасное удаление старых архивов на Windows временно недоступно: "
            "handle-relative удаление файлов ещё не реализовано. Используйте "
            "dry-run без --apply для предварительного просмотра."
        )
    directory = directory.expanduser()
    _reject_reparse_path_components(directory, "Каталог резервных копий")
    try:
        directory_info = directory.lstat()
    except OSError as exc:
        raise BackupError(f"Не удалось проверить каталог резервных копий: {exc}") from exc
    if _is_link_or_reparse_point(directory_info) or not stat.S_ISDIR(directory_info.st_mode):
        raise BackupError("Каталог резервных копий должен быть обычным каталогом, не ссылкой или reparse point.")
    directory_identity = _require_path_identity(directory_info, "каталог резервных копий")
    try:
        directory = directory.resolve(strict=True)
        resolved_info = directory.lstat()
    except OSError as exc:
        raise BackupError(f"Не удалось открыть каталог резервных копий: {exc}") from exc
    if (
        _is_link_or_reparse_point(resolved_info)
        or not stat.S_ISDIR(resolved_info.st_mode)
        or (resolved_info.st_dev, resolved_info.st_ino) != directory_identity
    ):
        raise BackupError("Каталог резервных копий был заменён во время проверки пути.")

    directory_fd: int | None = None
    if os.name == "posix":
        if (
            not getattr(os, "O_DIRECTORY", 0)
            or not getattr(os, "O_NOFOLLOW", 0)
            or os.open not in os.supports_dir_fd
            or os.stat not in os.supports_dir_fd
            or os.stat not in os.supports_follow_symlinks
            or os.unlink not in os.supports_dir_fd
            or os.scandir not in os.supports_fd
        ):
            raise BackupError(
                "Эта POSIX-система не поддерживает безопасную ротацию через "
                "directory descriptors; --apply/проверка отменены."
            )
        flags = (
            os.O_RDONLY
            | os.O_DIRECTORY
            | os.O_NOFOLLOW
            | getattr(os, "O_CLOEXEC", 0)
        )
        try:
            directory_fd = os.open(directory, flags)
            opened_info = os.fstat(directory_fd)
        except OSError as exc:
            if directory_fd is not None:
                closing_fd = directory_fd
                directory_fd = None
                try:
                    os.close(closing_fd)
                except OSError:
                    # close() may have released the fd before reporting an error.
                    # Never retry it or mask the primary open/fstat failure.
                    pass
            raise BackupError(
                f"Не удалось безопасно открыть каталог резервных копий: {exc}"
            ) from exc
        if (
            _is_link_or_reparse_point(opened_info)
            or not stat.S_ISDIR(opened_info.st_mode)
            or (opened_info.st_dev, opened_info.st_ino) != directory_identity
        ):
            closing_fd = directory_fd
            directory_fd = None
            try:
                os.close(closing_fd)
            except OSError:
                # Preserve the identity mismatch; the descriptor state is ambiguous.
                pass
            raise BackupError(
                "Каталог резервных копий был заменён при открытии для ротации."
            )

    try:
        return _prune_backups_in_directory(
            directory, keep, apply, directory_identity, directory_fd
        )
    finally:
        if directory_fd is not None:
            try:
                os.close(directory_fd)
            except OSError:
                pass


def _prune_backups_in_directory(
    directory: Path,
    keep: int,
    apply: bool,
    directory_identity: tuple[int, int],
    directory_fd: int | None,
) -> dict[str, Any]:
    def verify_backup_directory() -> None:
        try:
            current_info = directory.lstat()
        except OSError as exc:
            raise BackupError(f"Каталог резервных копий стал недоступен: {exc}") from exc
        if (
            _is_link_or_reparse_point(current_info)
            or not stat.S_ISDIR(current_info.st_mode)
            or (current_info.st_dev, current_info.st_ino) != directory_identity
        ):
            raise BackupError("Каталог резервных копий был заменён во время ротации.")
        if directory_fd is not None:
            opened_info = os.fstat(directory_fd)
            if (
                _is_link_or_reparse_point(opened_info)
                or not stat.S_ISDIR(opened_info.st_mode)
                or (opened_info.st_dev, opened_info.st_ino) != directory_identity
            ):
                raise BackupError(
                    "Открытый каталог резервных копий изменил identity во время ротации."
                )

    verified: list[tuple[datetime, Path, tuple[int, int, int, int, int]]] = []
    skipped: list[str] = []
    verify_backup_directory()
    try:
        if directory_fd is not None:
            with os.scandir(directory_fd) as entries:
                candidate_names = sorted(entry.name for entry in entries)
        else:
            candidate_names = sorted(item.name for item in directory.iterdir())
    except OSError as exc:
        raise BackupError(f"Не удалось прочитать каталог резервных копий: {exc}") from exc
    verify_backup_directory()

    for candidate_name in candidate_names:
        verify_backup_directory()
        candidate = directory / candidate_name
        if candidate.suffix.lower() != ".zip":
            continue
        try:
            identity_before = (
                _file_identity_at(directory_fd, candidate_name)
                if directory_fd is not None
                else _file_identity(candidate)
            )
            manifest = (
                verify_archive(candidate, directory_fd=directory_fd)
                if directory_fd is not None
                else verify_archive(candidate)
            )
            verify_backup_directory()
            identity_after = (
                _file_identity_at(directory_fd, candidate_name)
                if directory_fd is not None
                else _file_identity(candidate)
            )
            if identity_before != identity_after:
                raise BackupError("Архив изменился во время проверки.")
            created = _parse_utc_timestamp(manifest["created_utc"])
            verified.append((created, candidate, identity_after))
        except (BackupError, OSError, KeyError, TypeError, ValueError):
            # A failed archive check can coincide with replacement of the
            # storage directory. Do not misreport that path change as merely
            # one corrupt archive, especially when this is the last candidate.
            verify_backup_directory()
            skipped.append(candidate_name)

    verified.sort(key=lambda item: (item[0], item[1].name), reverse=True)
    obsolete = verified[keep:]
    removed: list[str] = []
    if apply:
        for _, candidate, expected_identity in obsolete:
            try:
                verify_backup_directory()
                # Recheck the exact archive in the held directory immediately before deletion.
                current_identity = (
                    _file_identity_at(directory_fd, candidate.name)
                    if directory_fd is not None
                    else _file_identity(candidate)
                )
                if current_identity != expected_identity:
                    raise BackupError("Архив был заменён после составления плана ротации.")
                if directory_fd is not None:
                    verify_archive(candidate, directory_fd=directory_fd)
                    if _file_identity_at(directory_fd, candidate.name) != expected_identity:
                        raise BackupError("Архив был заменён во время повторной проверки.")
                else:
                    verify_archive(candidate)
                    if _file_identity(candidate) != expected_identity:
                        raise BackupError("Архив был заменён во время повторной проверки.")
                verify_backup_directory()
                if directory_fd is not None:
                    # The name is resolved only inside the directory originally
                    # opened and verified above; a replacement at the old path
                    # cannot redirect this unlink to another directory.
                    os.unlink(candidate.name, dir_fd=directory_fd)
                else:
                    candidate.unlink()
                removed.append(candidate.name)
            except (BackupError, OSError):
                skipped.append(candidate.name)

    return {
        "verified_count": len(verified),
        "kept": [path.name for _, path, _ in verified[:keep]],
        "would_remove": [path.name for _, path, _ in obsolete],
        "removed": removed,
        "skipped": skipped,
        "applied": apply,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Резервное копирование остановленного сервера THERIAN.")
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup", help="Создать offline backup.")
    backup.add_argument("--source", type=Path, required=True)
    backup.add_argument("--output", type=Path, required=True)
    backup.add_argument("--server-stopped", action="store_true", help="Подтвердить, что Paper полностью остановлен.")
    backup.add_argument("--exclude", action="append", default=[], metavar="GLOB", help="Дополнительный glob исключения (можно повторять).")
    verify = commands.add_parser("verify", help="Проверить ZIP, manifest и SHA-256.")
    verify.add_argument("--archive", type=Path, required=True)
    restore = commands.add_parser("restore", help="Восстановить архив в новый каталог.")
    restore.add_argument("--archive", type=Path, required=True)
    restore.add_argument("--destination", type=Path, required=True)
    prune = commands.add_parser("prune", help="Показать или удалить старые проверенные архивы.")
    prune.add_argument("--directory", type=Path, required=True)
    prune.add_argument("--keep", type=int, required=True, help="Сколько последних проверенных архивов сохранить.")
    prune.add_argument("--apply", action="store_true", help="Фактически удалить старые проверенные архивы; без флага только показать план.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "backup":
            manifest = create_backup(args.source, args.output, args.exclude, args.server_stopped)
            print(f"Резервная копия создана: {args.output}")
            print(f"Файлов: {manifest['file_count']}; схема manifest: {manifest['schema_version']}")
        elif args.command == "verify":
            manifest = verify_archive(args.archive)
            print(f"Проверка пройдена: {args.archive}")
            print(f"Файлов: {manifest['file_count']}; создано (UTC): {manifest['created_utc']}")
        elif args.command == "restore":
            target = restore_backup(args.archive, args.destination)
            print(f"Восстановление завершено: {target}")
        elif args.command == "prune":
            result = prune_backups(args.directory, args.keep, args.apply)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (BackupError, OSError, zipfile.BadZipFile) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
    path: Path, expected_identity: tuple[int, int] | None = None
) -> bool:
    """Remove only the staging entry itself; never follow a replaced symlink."""
    try:
        initial_info = path.lstat()
    except FileNotFoundError:
        return True
    except OSError:
        return False

    # The caller may provide the identity captured immediately after mkdtemp.
    # Do not mistake a path that was already replaced for our staging tree.
    if expected_identity is not None and (
        initial_info.st_dev, initial_info.st_ino
    ) != expected_identity:
        return False

    # A staging path can be replaced between extraction and cleanup. Unlink a
    # symlink itself (including a dangling one) rather than chmod/rmtree its target.
    if _is_link_or_reparse_point(initial_info):
        try:
            if stat.S_ISDIR(initial_info.st_mode):
                path.rmdir()
            else:
                path.unlink()
        except OSError:
            return False
        return not os.path.lexists(path)
    if not stat.S_ISDIR(initial_info.st_mode):
        # The staging entry must be a directory. A regular file or special
        # object here is a replacement, not something cleanup owns.
        return False

    if os.name == "posix":
        open_flags = (
            os.O_RDONLY
            | getattr(os, "O_DIRECTORY", 0)
            | getattr(os, "O_NOFOLLOW", 0)
        )
        if (
            getattr(os, "O_DIRECTORY", 0)
            and getattr(os, "O_NOFOLLOW", 0)
            and os.open in os.supports_dir_fd
            and os.stat in os.supports_dir_fd
            and os.stat in os.supports_follow_symlinks
            and os.chmod in os.supports_dir_fd
            and os.chmod in os.supports_follow_symlinks
        ):
            parent_fd = -1
            directory_fd = -1
            descriptor_close_error = None
            writable_tree_complete = True
            try:
                # The staging root itself may already have mode 000. Open its
                # parent first, then chmod the owned entry relative to that
                # descriptor without following a swapped symlink.
                parent_fd = os.open(path.parent, open_flags)
                current_info = os.stat(
                    path.name, dir_fd=parent_fd, follow_symlinks=False
                )
                expected = expected_identity or (
                    initial_info.st_dev, initial_info.st_ino
                )
                if (
                    not _is_link_or_reparse_point(current_info)
                    and stat.S_ISDIR(current_info.st_mode)
                    and (current_info.st_dev, current_info.st_ino) == expected
                ):
                    os.chmod(
                        path.name, 0o700, dir_fd=parent_fd,
                        follow_symlinks=False,
                    )
                    after_chmod = os.stat(
                        path.name, dir_fd=parent_fd, follow_symlinks=False
                    )
                    if (
                        not _is_link_or_reparse_point(after_chmod)
                        and stat.S_ISDIR(after_chmod.st_mode)
                        and (after_chmod.st_dev, after_chmod.st_ino) == expected
                    ):
                        directory_fd = os.open(
                            path.name, open_flags, dir_fd=parent_fd
                        )
                        opened_info = os.fstat(directory_fd)
                        if (
                            not _is_link_or_reparse_point(opened_info)
                            and stat.S_ISDIR(opened_info.st_mode)
                            and (opened_info.st_dev, opened_info.st_ino) == expected
                        ):
                            writable_tree_complete = _make_staging_tree_writable(
                                directory_fd
                            )
            except OSError:
                pass
            finally:
                descriptor_close_error = _close_descriptors_once(
                    (directory_fd, parent_fd)
                )
            if descriptor_close_error is not None or not writable_tree_complete:
                # Any ambiguous descendant or root/parent close leaves staging
                # in place; do not fall through to path-based recursive deletion.
                return False
    # Do not let cleanup delete a different directory that replaced staging
    # while permissions were being relaxed. A late symlink is unlinked as an
    # entry; a different ordinary directory is left untouched for inspection.
    try:
        current_info = path.lstat()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    if _is_link_or_reparse_point(current_info):
        try:
            if stat.S_ISDIR(current_info.st_mode):
                path.rmdir()
            else:
                path.unlink()
        except OSError:
            return False
        return not os.path.lexists(path)
    if (
        not stat.S_ISDIR(current_info.st_mode)
        or (current_info.st_dev, current_info.st_ino)
        != (initial_info.st_dev, initial_info.st_ino)
    ):
        return False

    # shutil.rmtree is only resistant to symlink-swap attacks when its
    # implementation uses the platform's fd-based traversal. On platforms
    # without that guarantee, leave the private staging tree for manual cleanup
    # rather than recursively deleting through a path that may have been swapped.
    if not getattr(shutil.rmtree, "avoids_symlink_attacks", False):
        return False
    try:
        shutil.rmtree(path)
    except OSError:
        pass
    return not os.path.lexists(path)


def _verify_temporary_archive_identity(
    path: Path, expected_identity: tuple[int, int]
) -> None:
    try:
        info = path.lstat()
    except OSError as exc:
        raise BackupError(f"Временный архив исчез или стал недоступен: {path}: {exc}") from exc
    if (
        _is_link_or_reparse_point(info)
        or not stat.S_ISREG(info.st_mode)
        or (info.st_dev, info.st_ino) != expected_identity
    ):
        raise BackupError(
            f"Временный архив был заменён во время резервного копирования: {path}"
        )


def _fsync_parent_directory(
    directory: Path, expected_identity: tuple[int, int]
) -> None:
    """Persist the published entry and newly created parent directories on POSIX."""
    if os.name != "posix":
        return
    if (
        not getattr(os, "O_DIRECTORY", 0)
        or not getattr(os, "O_NOFOLLOW", 0)
        or os.open not in os.supports_dir_fd
    ):
        raise BackupError(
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
        current_fd = os.open(directory, flags)
        current_info = os.fstat(current_fd)
        if (
            _is_link_or_reparse_point(current_info)
            or not stat.S_ISDIR(current_info.st_mode)
            or (current_info.st_dev, current_info.st_ino) != expected_identity
        ):
            raise BackupError(
                f"Каталог публикации был заменён перед fsync: {directory}"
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
                    raise BackupError(
                        f"Не удалось безопасно проверить родительский каталог публикации: {directory}"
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
        raise BackupError(
            f"Не удалось синхронизировать каталог публикации и его родительские каталоги: "
            f"{directory}: {exc}"
        ) from exc
    finally:
        if current_fd >= 0:
            try:
                os.close(current_fd)
            except OSError:
                pass


def _verify_directory_entry_identity(
    name: str, directory_fd: int, expected_identity: tuple[int, int], description: str
) -> os.stat_result:
    try:
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    except OSError as exc:
        raise BackupError(f"{description} недоступен в открытом каталоге: {exc}") from exc
    if (
        _is_link_or_reparse_point(info)
        or not stat.S_ISREG(info.st_mode)
        or (info.st_dev, info.st_ino) != expected_identity
    ):
        raise BackupError(f"{description} не ссылается на проверенный временный ZIP в открытом каталоге.")
    return info


def _unlink_owned_temporary_archive_at(
    name: str, directory_fd: int, expected_identity: tuple[int, int]
) -> None:
    try:
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise BackupError(f"Не удалось проверить временный архив в открытом каталоге: {exc}") from exc
    if (
        _is_link_or_reparse_point(info)
        or not stat.S_ISREG(info.st_mode)
        or (info.st_dev, info.st_ino) != expected_identity
    ):
        raise BackupError("Временная запись была заменена; посторонний объект оставлен без изменений.")
    try:
        os.unlink(name, dir_fd=directory_fd)
    except OSError as exc:
        raise BackupError(f"Не удалось удалить временный архив из открытого каталога: {exc}") from exc


def _unlink_owned_temporary_archive(
    path: Path, expected_identity: tuple[int, int]
) -> None:
    """Unlink a temporary archive only while its directory entry is still ours."""
    try:
        current_info = path.lstat()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise BackupError(f"Не удалось проверить временный архив перед удалением: {path}: {exc}") from exc
    if (
        _is_link_or_reparse_point(current_info)
        or not stat.S_ISREG(current_info.st_mode)
        or (current_info.st_dev, current_info.st_ino) != expected_identity
    ):
        raise BackupError(
            f"Временный путь архива был заменён; посторонний объект оставлен без изменений: {path}"
        )
    try:
        path.unlink()
    except OSError as exc:
        raise BackupError(f"Не удалось удалить временный архив: {path}: {exc}") from exc


def create_backup(source: Path, output: Path, exclude: list[str], server_stopped: bool) -> dict[str, Any]:
    if sys.platform == "win32":
        raise BackupError(
            "Создание резервной копии на Windows временно отключено: "
            "публикация ZIP требует handle-relative операций с каталогом назначения."
        )
    if not server_stopped:
        raise BackupError("Остановите Paper и повторите команду с --server-stopped.")
    source = source.expanduser()
    _reject_reparse_path_components(source, "Путь исходного сервера")
    try:
        source_info = source.lstat()
    except OSError as exc:
        raise BackupError(f"Не удалось проверить каталог исходного сервера: {exc}") from exc
    if _is_link_or_reparse_point(source_info) or not stat.S_ISDIR(source_info.st_mode):
        raise BackupError("Каталог исходного сервера должен быть обычным каталогом, не ссылкой или reparse point.")
    source_identity = _require_path_identity(source_info, "исходный каталог сервера")
    try:
        source = source.resolve(strict=True)
        resolved_source_info = source.lstat()
    except OSError as exc:
        raise BackupError(f"Не удалось открыть каталог исходного сервера: {exc}") from exc
    if (
        _is_link_or_reparse_point(resolved_source_info)
        or not stat.S_ISDIR(resolved_source_info.st_mode)
        or (resolved_source_info.st_dev, resolved_source_info.st_ino) != source_identity
    ):
        raise BackupError("Каталог исходного сервера был заменён во время проверки пути.")
    output = output.expanduser()
    _reject_reparse_path_components(output, "Путь выходного архива")
    # Reject the final symlink/reparse point before resolve(), which would otherwise follow it.
    try:
        output_info = output.lstat()
    except FileNotFoundError:
        output_info = None
    except OSError as exc:
        raise BackupError(f"Не удалось проверить путь выходного архива: {exc}") from exc
    if output_info is not None and _is_link_or_reparse_point(output_info):
        raise BackupError("Путь выходного архива не должен быть ссылкой или reparse point.")
    output = output.resolve()
    if output == source or source in output.parents:
        raise BackupError("Архив должен находиться вне каталога исходного сервера.")
    if output.exists():
        raise BackupError(f"Файл уже существует, перезапись запрещена: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        output_parent_info = output.parent.lstat()
    except OSError as exc:
        raise BackupError(f"Не удалось проверить каталог публикации архива: {exc}") from exc
    if (
        _is_link_or_reparse_point(output_parent_info)
        or not stat.S_ISDIR(output_parent_info.st_mode)
    ):
        raise BackupError("Каталог публикации архива должен быть обычным каталогом.")
    output_parent_identity = _require_path_identity(output_parent_info, "каталог публикации архива")

    files, directories, directory_identities, file_identities = _iter_source_tree(source, exclude)

    def verify_source_directories(relative: str | None = None) -> None:
        if relative is None:
            identities_to_check = directory_identities.items()
        else:
            parts = Path(relative).parts
            ancestors = [""]
            for index in range(1, len(parts) + 1):
                candidate = Path(*parts[:index]).as_posix()
                if candidate in directory_identities:
                    ancestors.append(candidate)
            identities_to_check = (
                (item, directory_identities[item])
                for item in ancestors
            )
        for directory_relative, expected_identity in identities_to_check:
            directory_path = (
                source if not directory_relative
                else source.joinpath(*Path(directory_relative).parts)
            )
            try:
                current_info = directory_path.lstat()
            except OSError as exc:
                raise BackupError(
                    f"Не удалось повторно проверить каталог исходного сервера "
                    f"{directory_relative or '.'}: {exc}"
                ) from exc
            if (
                _is_link_or_reparse_point(current_info)
                or not stat.S_ISDIR(current_info.st_mode)
                or (current_info.st_dev, current_info.st_ino) != expected_identity
            ):
                raise BackupError(
                    f"Каталог исходного сервера был заменён во время резервного копирования: "
                    f"{directory_relative or '.'}"
                )

    if not files and not directories:
        raise BackupError("В исходном каталоге не найдено данных для резервного копирования.")

    manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "created_utc": _format_utc_timestamp(datetime.now(timezone.utc)),
        "source_directory_name": source.name,
        "root_metadata": _source_metadata(
            _source_directory_info_from_root(
                source, source_identity, "", directory_identities
            )
        ),
        "file_count": len(files),
        "directory_count": len(directories),
        "directories": [],
        "files": [],
    }

    fd, temp_name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    temp_path = Path(temp_name)
    temp_identity: tuple[int, int] | None = None
    output_parent_fd = -1
    published = False
    publication_durable = os.name != "posix"
    try:
        if os.name == "posix":
            required_dir_fd_apis = (os.open, os.stat, os.link, os.unlink)
            if (
                not getattr(os, "O_DIRECTORY", 0)
                or not getattr(os, "O_NOFOLLOW", 0)
                or any(api not in os.supports_dir_fd for api in required_dir_fd_apis)
            ):
                raise BackupError(
                    "POSIX-система не поддерживает descriptor-relative публикацию ZIP."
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
                raise BackupError(
                    "Каталог публикации был заменён до открытия безопасного дескриптора."
                )
        temp_info = os.fstat(fd)
        temp_identity = _require_path_identity(temp_info, "временный ZIP-архив")
        if output_parent_fd >= 0:
            _verify_directory_entry_identity(
                temp_path.name, output_parent_fd, temp_identity, "Временный ZIP-архив"
            )
        temp_stream = os.fdopen(fd, "w+b")
        fd = -1
        try:
            with zipfile.ZipFile(temp_stream, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                for directory_path, relative in directories:
                    verify_source_directories(relative)
                    metadata = _source_metadata(
                        _source_directory_info_from_root(
                            source, source_identity, relative, directory_identities
                        )
                    )
                    entry = zipfile.ZipInfo(relative + "/")
                    entry.create_system = 3
                    entry.external_attr = (stat.S_IFDIR | metadata["mode"]) << 16
                    archive.writestr(entry, b"")
                    manifest["directories"].append({"path": relative, **metadata})
                for file_path, relative in files:
                    verify_source_directories(relative)
                    source_stream, opened_info = _open_source_file_from_root(
                        source,
                        source_identity,
                        relative,
                        directory_identities,
                        file_identities[relative],
                    )
                    with source_stream:
                        metadata = _source_metadata(opened_info)
                        entry = zipfile.ZipInfo(relative)
                        entry.create_system = 3
                        entry.compress_type = zipfile.ZIP_DEFLATED
                        entry.file_size = opened_info.st_size
                        entry.external_attr = (stat.S_IFREG | metadata["mode"]) << 16
                        with archive.open(entry, "w") as archive_stream:
                            size, digest = _hash_stream(source_stream, archive_stream)
                        final_info = os.fstat(source_stream.fileno())
                        stable_before = (
                            opened_info.st_dev, opened_info.st_ino, opened_info.st_size,
                            opened_info.st_mtime_ns, opened_info.st_ctime_ns,
                        )
                        stable_after = (
                            final_info.st_dev, final_info.st_ino, final_info.st_size,
                            final_info.st_mtime_ns, final_info.st_ctime_ns,
                        )
                        if stable_before != stable_after or size != opened_info.st_size:
                            raise BackupError(f"Исходный файл изменился во время резервного копирования: {relative}")
                    manifest["files"].append({"path": relative, "size": size, "sha256": digest, **metadata})
                archive.writestr(
                    MANIFEST_NAME,
                    json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                )
            temp_stream.flush()
            os.fsync(temp_stream.fileno())
        except BaseException:
            # Keep the primary write/finalization error if closing the stream
            # also fails. The mkstemp descriptor remains the only writable handle.
            try:
                temp_stream.close()
            except BaseException:
                pass
            raise
        else:
            temp_stream.close()
        # Verify the same temporary file that mkstemp created. A path swap
        # during verification must never be accepted for publication.
        _verify_temporary_archive_identity(temp_path, temp_identity)
        verify_archive(temp_path, directory_fd=output_parent_fd if output_parent_fd >= 0 else None)
        if output_parent_fd >= 0:
            _verify_directory_entry_identity(
                temp_path.name, output_parent_fd, temp_identity, "Временный ZIP-архив"
            )
        else:
            _verify_temporary_archive_identity(temp_path, temp_identity)
        verify_source_directories()
        try:
            current_source_info = source.lstat()
        except OSError as exc:
            raise BackupError(f"Не удалось повторно проверить каталог исходного сервера: {exc}") from exc
        if (
            _is_link_or_reparse_point(current_source_info)
            or not stat.S_ISDIR(current_source_info.st_mode)
            or (current_source_info.st_dev, current_source_info.st_ino) != source_identity
        ):
            raise BackupError("Каталог исходного сервера изменился во время резервного копирования.")
        _verify_temporary_archive_identity(temp_path, temp_identity)
        if output_parent_fd >= 0:
            _verify_directory_entry_identity(
                temp_path.name, output_parent_fd, temp_identity, "Временный ZIP-архив"
            )
        # mkstemp created the archive with restrictive permissions; do not
        # chmod through the pathname, which could now refer to a replacement.
        # Hard-link publication is exclusive and will not overwrite a concurrent output.
        try:
            if output_parent_fd >= 0:
                os.link(
                    temp_path.name, output.name,
                    src_dir_fd=output_parent_fd, dst_dir_fd=output_parent_fd,
                    follow_symlinks=False,
                )
            else:
                os.link(temp_path, output)
        except FileExistsError:
            raise BackupError(f"Файл уже существует, перезапись запрещена: {output}")
        published = True
        try:
            output_info = (
                os.stat(output.name, dir_fd=output_parent_fd, follow_symlinks=False)
                if output_parent_fd >= 0 else output.lstat()
            )
        except OSError as exc:
            raise BackupError(
                f"Конечный путь архива опубликован, но его identity не удалось проверить: "
                f"{output}. Не используйте этот файл до ручной проверки."
            ) from exc
        if (
            _is_link_or_reparse_point(output_info)
            or not stat.S_ISREG(output_info.st_mode)
            or (output_info.st_dev, output_info.st_ino) != temp_identity
        ):
            raise BackupError(
                f"Конечный путь архива опубликован, но не ссылается на проверенный "
                f"временный ZIP: {output}. Не используйте этот файл; временный путь "
                f"оставлен для проверки: {temp_path}"
            )
        if os.name == "posix":
            _fsync_parent_directory(output.parent, output_parent_identity)
        publication_durable = True
        try:
            if output_parent_fd >= 0:
                _unlink_owned_temporary_archive_at(
                    temp_path.name, output_parent_fd, temp_identity
                )
            else:
                _unlink_owned_temporary_archive(temp_path, temp_identity)
        except (BackupError, OSError) as exc:
            raise BackupError(
                f"Резервная копия создана и проверена: {output}. "
                f"Не удалось безопасно удалить временный файл {temp_path.name}: {exc}"
            ) from exc
    except BaseException as original_error:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        if temp_identity is None:
            # Without a successful fstat we cannot prove that the temporary
            # pathname still refers to the file returned by mkstemp. Preserve
            # it for inspection rather than risk deleting a replacement.
            raise BackupError(
                f"Не удалось определить владельца временного архива; файл оставлен: "
                f"{temp_path}. Исходная ошибка: {original_error}"
            ) from original_error
        # The hard link may already have published the final archive even if a
        # signal arrived before the in-memory published flag was updated.
        try:
            output_info = (
                os.stat(output.name, dir_fd=output_parent_fd, follow_symlinks=False)
                if output_parent_fd >= 0 else output.lstat()
            )
        except OSError:
            output_info = None
        if (
            output_info is not None
            and not _is_link_or_reparse_point(output_info)
            and stat.S_ISREG(output_info.st_mode)
            and (output_info.st_dev, output_info.st_ino) == temp_identity
        ):
            if not publication_durable:
                raise BackupError(
                    f"Резервная копия опубликована, но сохранение записи каталога "
                    f"не подтверждено: {output}. Временный файл оставлен для проверки: "
                    f"{temp_path}. Исходная ошибка: {original_error}"
                ) from original_error
            cleanup_error = None
            try:
                if output_parent_fd >= 0:
                    _unlink_owned_temporary_archive_at(
                        temp_path.name, output_parent_fd, temp_identity
                    )
                else:
                    _unlink_owned_temporary_archive(temp_path, temp_identity)
            except (BackupError, OSError) as exc:
                cleanup_error = exc
            if cleanup_error is not None:
                raise BackupError(
                    f"Резервная копия создана и проверена: {output}. "
                    f"После публикации поступило прерывание или ошибка: {original_error}. "
                    f"Временный файл {temp_path} оставлен без изменения: {cleanup_error}"
                ) from original_error
            raise BackupError(
                f"Резервная копия создана и проверена: {output}. "
                f"После публикации поступило прерывание или ошибка: {original_error}"
            ) from original_error
        if not published:
            try:
                if output_parent_fd >= 0:
                    _unlink_owned_temporary_archive_at(
                        temp_path.name, output_parent_fd, temp_identity
                    )
                else:
                    _unlink_owned_temporary_archive(temp_path, temp_identity)
            except (BackupError, OSError) as cleanup_error:
                raise BackupError(
                    f"Резервная копия не опубликована; временный архив не удалось удалить: "
                    f"{temp_path}. Исходная ошибка: {original_error}; ошибка очистки: {cleanup_error}"
                ) from original_error
            if os.path.lexists(temp_path):
                raise BackupError(
                    f"Резервная копия не опубликована; временный архив остался на диске: "
                    f"{temp_path}. Исходная ошибка: {original_error}"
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
                    raise BackupError(
                        f"Не удалось закрыть дескриптор каталога публикации: {close_error}"
                    ) from close_error
    return manifest


def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BackupError(f"Manifest содержит повторяющийся ключ: {key}")
        result[key] = value
    return result


def _read_manifest(
    archive: zipfile.ZipFile,
) -> tuple[dict[str, Any], dict[str, zipfile.ZipInfo], dict[str, zipfile.ZipInfo | None]]:
    infos = archive.infolist()
    names = [info.filename for info in infos]
    if len(names) != len(set(names)):
        raise BackupError("Архив содержит повторяющиеся имена файлов.")
    if MANIFEST_NAME not in names:
        raise BackupError("В архиве отсутствует manifest.")
    entries = {info.filename: info for info in infos}
    manifest_info = entries[MANIFEST_NAME]
    manifest_mode = (manifest_info.external_attr >> 16) & 0xFFFF
    manifest_type = stat.S_IFMT(manifest_mode)
    if (
        manifest_info.is_dir()
        or stat.S_ISLNK(manifest_mode)
        or manifest_type not in (0, stat.S_IFREG)
    ):
        raise BackupError("Manifest должен быть обычным файлом.")
    if manifest_info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise BackupError("Manifest использует неподдерживаемый метод сжатия ZIP.")
    if manifest_info.file_size > MAX_MANIFEST_BYTES:
        raise BackupError("Manifest превышает допустимый размер.")
    try:
        # Do not trust the ZIP central-directory size as a decompression limit:
        # a malformed entry can declare a small size and expand much further.
        manifest_bytes = bytearray()
        with archive.open(manifest_info, "r") as manifest_stream:
            while True:
                remaining = MAX_MANIFEST_BYTES - len(manifest_bytes)
                chunk = manifest_stream.read(min(1024 * 1024, remaining + 1))
                if not chunk:
                    break
                manifest_bytes.extend(chunk)
                if len(manifest_bytes) > MAX_MANIFEST_BYTES:
                    raise BackupError("Manifest превышает допустимый размер после распаковки.")
        manifest = json.loads(
            bytes(manifest_bytes).decode("utf-8"),
            object_pairs_hook=_reject_duplicate_json_keys,
        )
    except BackupError:
        raise
    except (
        UnicodeDecodeError, json.JSONDecodeError, OSError, RuntimeError,
        RecursionError, EOFError, zipfile.BadZipFile, zlib.error,
    ) as exc:
        raise BackupError(f"Manifest повреждён: {exc}") from exc
    if not isinstance(manifest, dict):
        raise BackupError("Неподдерживаемая версия manifest.")
    _parse_utc_timestamp(manifest.get("created_utc"))
    schema_version = manifest.get("schema_version")
    if (
        not isinstance(schema_version, int)
        or isinstance(schema_version, bool)
        or schema_version not in (1, SCHEMA_VERSION)
    ):
        raise BackupError("Неподдерживаемая версия manifest.")
    if schema_version == 2:
        _validate_metadata(manifest.get("root_metadata", {}), "<root>")
    else:
        manifest.setdefault("directories", [])
        manifest.setdefault("directory_count", 0)

    files = manifest.get("files")
    directories = manifest.get("directories")
    if (
        not isinstance(files, list)
        or not isinstance(manifest.get("file_count"), int)
        or isinstance(manifest.get("file_count"), bool)
        or manifest.get("file_count") != len(files)
        or not isinstance(directories, list)
        or not isinstance(manifest.get("directory_count"), int)
        or isinstance(manifest.get("directory_count"), bool)
        or manifest.get("directory_count") != len(directories)
    ):
        raise BackupError("Некорректные списки файлов или каталогов в manifest.")

    expected_files: dict[str, zipfile.ZipInfo] = {}
    expected_directories: dict[str, zipfile.ZipInfo | None] = {}
    portable_names: set[str] = set()
    portable_components: dict[str, str] = {}
    for item in directories:
        if not isinstance(item, dict):
            raise BackupError("Некорректная запись каталога в manifest.")
        key = _safe_relative_path(item.get("path")).as_posix()
        archive_name = key + "/"
        _register_portable_path(key, portable_names, portable_components)
        if key in expected_directories or key in expected_files or archive_name not in entries:
            raise BackupError(f"Каталог отсутствует или повторяется в архиве: {key}")
        info = entries[archive_name]
        mode = (info.external_attr >> 16) & 0xFFFF
        file_type = stat.S_IFMT(mode)
        if (
            info.compress_type != zipfile.ZIP_STORED
            or not info.is_dir()
            or info.file_size != 0
            or stat.S_ISLNK(mode)
            or file_type not in (0, stat.S_IFDIR)
        ):
            raise BackupError(f"Неподдерживаемый тип каталога в архиве: {key}")
        if schema_version == 2:
            _validate_metadata(item, key)
        expected_directories[key] = info

    for item in files:
        if not isinstance(item, dict):
            raise BackupError("Некорректная запись файла в manifest.")
        key = _safe_relative_path(item.get("path")).as_posix()
        _register_portable_path(key, portable_names, portable_components)
        if key in expected_files or key in expected_directories or key not in entries:
            raise BackupError(f"Файл отсутствует или повторяется в архиве: {key}")
        info = entries[key]
        mode = (info.external_attr >> 16) & 0xFFFF
        file_type = stat.S_IFMT(mode)
        if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise BackupError(f"Неподдерживаемый метод сжатия ZIP: {key}")
        if stat.S_ISLNK(mode) or info.is_dir() or file_type not in (0, stat.S_IFREG):
            raise BackupError(f"Неподдерживаемый тип записи в архиве: {key}")
        if not isinstance(item.get("size"), int) or isinstance(item.get("size"), bool) or item["size"] < 0:
            raise BackupError(f"Некорректный размер файла: {key}")
        if info.file_size != item["size"]:
            raise BackupError(f"Размер в ZIP и manifest не совпадает: {key}")
        digest = item.get("sha256")
        if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest.lower()):
            raise BackupError(f"Некорректная SHA-256 запись: {key}")
        if schema_version == 2:
            _validate_metadata(item, key)
        expected_files[key] = info

    if schema_version == 1:
        inferred_directories: set[str] = set()
        for key in expected_files:
            parent = PurePosixPath(key).parent
            while parent != PurePosixPath("."):
                inferred_directories.add(parent.as_posix())
                parent = parent.parent
        expected_directories = {key: None for key in inferred_directories}
        conflicting_paths = set(expected_directories).intersection(expected_files)
        if conflicting_paths:
            conflict = sorted(conflicting_paths)[0]
            raise BackupError(f"Файл одновременно используется как каталог: {conflict}")
        expected_entries = set(expected_files) | {MANIFEST_NAME}
    else:
        all_directories = set(expected_directories)
        for key in [*expected_directories, *expected_files]:
            parent = PurePosixPath(key).parent
            while parent != PurePosixPath("."):
                if parent.as_posix() not in all_directories:
                    raise BackupError(f"В manifest отсутствует родительский каталог: {parent.as_posix()}")
                parent = parent.parent
        expected_entries = set(expected_files) | {key + "/" for key in expected_directories} | {MANIFEST_NAME}

    if set(entries) != expected_entries:
        raise BackupError("Архив содержит файлы или каталоги, не описанные в manifest.")
    return manifest, expected_files, expected_directories


def _register_portable_path(value: str, portable_names: set[str], portable_components: dict[str, str]) -> None:
    """Reject case/Unicode-normalization collisions in paths and prefixes."""
    parts = value.split("/")
    for index in range(1, len(parts) + 1):
        prefix = "/".join(parts[:index])
        folded = unicodedata.normalize("NFC", prefix).casefold()
        previous = portable_components.get(folded)
        if previous is not None and previous != prefix:
            raise BackupError(f"Путь конфликтует без учёта регистра: {value}")
        portable_components[folded] = prefix
    portable_key = unicodedata.normalize("NFC", value).casefold()
    if portable_key in portable_names:
        raise BackupError(f"Путь конфликтует без учёта регистра: {value}")
    portable_names.add(portable_key)


def _validate_metadata(item: dict[str, Any], key: str) -> None:
    if not isinstance(item, dict):
        raise BackupError(f"Некорректные метаданные: {key}")
    mode = item.get("mode")
    mtime_ns = item.get("mtime_ns")
    if not isinstance(mode, int) or isinstance(mode, bool) or not 0 <= mode <= 0o777:
        raise BackupError(f"Некорректные права доступа: {key}")
    if (
        not isinstance(mtime_ns, int)
        or isinstance(mtime_ns, bool)
        or not -(2**63) <= mtime_ns <= (2**63 - 1)
    ):
        raise BackupError(f"Некорректная временная метка: {key}")


@contextmanager
def _open_zip_archive(
    archive_path: Path, directory_fd: int | None = None
) -> Iterator[zipfile.ZipFile]:
    """Open one regular archive, optionally relative to a held directory descriptor."""
    archive_path = archive_path.expanduser()
    if directory_fd is None:
        _reject_reparse_path_components(archive_path, "Путь архива")
        path_name: str | Path = archive_path
        try:
            path_info = archive_path.lstat()
        except OSError as exc:
            raise BackupError(f"Не удалось проверить путь архива: {exc}") from exc
    else:
        path_name = archive_path.name
        if path_name in ("", ".", "..") or Path(path_name).name != path_name:
            raise BackupError("Для descriptor-relative открытия требуется имя файла без пути.")
        try:
            path_info = os.stat(
                path_name, dir_fd=directory_fd, follow_symlinks=False
            )
        except OSError as exc:
            raise BackupError(f"Не удалось проверить архив в открытом каталоге: {exc}") from exc
    if _is_link_or_reparse_point(path_info):
        raise BackupError("Архив не должен быть ссылкой или reparse point.")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        if directory_fd is None:
            descriptor = os.open(path_name, flags)
        else:
            descriptor = os.open(path_name, flags, dir_fd=directory_fd)
    except OSError as exc:
        raise BackupError(f"Не удалось безопасно открыть архив: {exc}") from exc

    stream = None
    try:
        opened_info = os.fstat(descriptor)
        if not stat.S_ISREG(opened_info.st_mode):
            raise BackupError("Путь архива должен указывать на обычный файл.")
        # O_NOFOLLOW is not available everywhere; compare the pre-open path identity
        # with the opened descriptor to detect a final-component replacement.
        if path_info.st_dev != opened_info.st_dev or path_info.st_ino != opened_info.st_ino:
            raise BackupError("Файл архива изменился во время открытия.")
        stream = os.fdopen(descriptor, "rb")
        descriptor = -1
        try:
            archive = zipfile.ZipFile(stream, "r")
        except (zipfile.BadZipFile, ValueError, OSError, EOFError) as exc:
            raise BackupError(f"Некорректный ZIP-архив: {exc}") from exc

        try:
            yield archive
        finally:
            try:
                archive.close()
            finally:
                stream.close()
    except BaseException:
        # Also close the transferred descriptor if archive construction is interrupted.
        # A secondary close failure must not replace the original exception.
        if stream is not None and not stream.closed:
            try:
                stream.close()
            except BaseException:
                pass
        raise
    finally:
        if descriptor >= 0:
            os.close(descriptor)

def _verify_open_archive(archive: zipfile.ZipFile) -> dict[str, Any]:
    try:
        # Reading every listed member to EOF checks ZIP CRC; the declared size
        # is enforced before accepting the decompressed payload.
        manifest, expected, _ = _read_manifest(archive)
        manifest_items = {item["path"]: item for item in manifest["files"]}
        for relative, info in expected.items():
            item = manifest_items[relative]
            with archive.open(info, "r") as stream:
                size, digest = _hash_stream(stream, max_bytes=item["size"])
            if size != item["size"]:
                raise BackupError(f"Размер не совпадает: {relative}")
            if digest != item["sha256"].lower():
                raise BackupError(f"SHA-256 не совпадает: {relative}")
        return manifest
    except (
        zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError,
        OSError, zlib.error,
    ) as exc:
        raise BackupError(f"Не удалось проверить содержимое ZIP-архива: {exc}") from exc


def verify_archive(
    archive_path: Path, *, directory_fd: int | None = None
) -> dict[str, Any]:
    with _open_zip_archive(archive_path, directory_fd=directory_fd) as archive:
        return _verify_open_archive(archive)


def _publish_directory_noreplace(staging: Path, destination: Path) -> None:
    """Atomically publish a directory only if the destination does not exist.

    Windows os.rename has no-replace semantics. Linux uses renameat2 with
    RENAME_NOREPLACE. Unknown platforms fail closed rather than falling back
    to POSIX os.rename, which may replace an empty destination directory.
    """
    if os.name == "nt":
        os.rename(staging, destination)
        return
    if sys.platform.startswith("linux"):
        try:
            renameat2 = getattr(ctypes.CDLL(None, use_errno=True), "renameat2")
        except (AttributeError, OSError) as exc:
            raise BackupError(
                "На этой Linux-системе недоступен renameat2; безопасная публикация "
                "каталога без перезаписи не поддерживается."
            ) from exc
        renameat2.argtypes = [
            ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint
        ]
        renameat2.restype = ctypes.c_int
        result = renameat2(
            -100, os.fsencode(staging), -100, os.fsencode(destination), 1
        )
        if result != 0:
            error_number = ctypes.get_errno() or errno.EIO
            if error_number == errno.EEXIST:
                raise FileExistsError(
                    error_number, os.strerror(error_number), os.fspath(destination)
                )
            unsupported_errors = {errno.ENOSYS, errno.EINVAL}
            for error_name in ("EOPNOTSUPP", "ENOTSUP"):
                error_value = getattr(errno, error_name, None)
                if error_value is not None:
                    unsupported_errors.add(error_value)
            if error_number in unsupported_errors:
                raise BackupError(
                    "Ядро Linux или файловая система не поддерживает атомарную "
                    "публикацию каталога с RENAME_NOREPLACE. Восстановление отменено; "
                    "небезопасная замена через обычный rename не выполняется."
                ) from OSError(
                    error_number, os.strerror(error_number), os.fspath(destination)
                )
            raise OSError(error_number, os.strerror(error_number), os.fspath(destination))
        return
    raise BackupError(
        f"Безопасная атомарная публикация каталога без перезаписи "
        f"не реализована для платформы {sys.platform!r}."
    )


def restore_backup(archive_path: Path, destination: Path) -> Path:
    raw_destination = destination.expanduser()
    if raw_destination.name in ("", ".", ".."):
        raise BackupError("Укажите имя нового каталога для восстановления.")
    if raw_destination.exists() or raw_destination.is_symlink():
        raise BackupError(f"Каталог назначения уже существует или является ссылкой: {raw_destination}")
    _reject_reparse_path_components(raw_destination.parent, "Родительский каталог восстановления")
    parent = raw_destination.parent.resolve()
    destination = parent / raw_destination.name
    if destination.exists() or destination.is_symlink():
        raise BackupError(f"Каталог назначения уже существует или является ссылкой: {destination}")
    staging: Path | None = None
    staging_identity: tuple[int, int] | None = None
    try:
        # Verification and extraction share one open descriptor, so replacing
        # the archive path after validation cannot substitute different bytes.
        with _open_zip_archive(archive_path) as archive:
            manifest = _verify_open_archive(archive)
            _, expected_files, expected_directories = _read_manifest(archive)
            # Windows currently has no equivalent handle-relative staging backend.
            # Path-based lstat/reparse checks cannot close the race between checking
            # a nested component and opening it. Refuse restore until operations can
            # be anchored to verified directory handles instead of path strings.
            if sys.platform == "win32":
                raise BackupError(
                    "Безопасное восстановление на Windows временно недоступно: "
                    "защита от конкурентной подмены вложенных каталогов через "
                    "handle-relative I/O ещё не реализована. Архив проверен; "
                    "файловая система назначения не изменена."
                )
            descriptor_staging_io = _supports_staging_directory_descriptors()
            if os.name == "posix" and not descriptor_staging_io:
                raise BackupError(
                    "Эта POSIX-система не поддерживает безопасное восстановление через "
                    "относительные файловые дескрипторы; распаковка отменена."
                )
            # Delay filesystem changes until the archive, manifest and required I/O capabilities pass validation.
            parent.mkdir(parents=True, exist_ok=True)
            directory_items = {item["path"]: item for item in manifest["directories"]}
            file_items = {item["path"]: item for item in manifest["files"]}
            required_bytes = sum(item["size"] for item in file_items.values())
            free_bytes = shutil.disk_usage(parent).free
            safety_margin = min(64 * 1024 * 1024, max(1024 * 1024, required_bytes // 20))
            if required_bytes + safety_margin > free_bytes:
                raise BackupError(
                    f"Недостаточно свободного места для восстановления: "
                    f"нужно около {required_bytes + safety_margin} байт, доступно {free_bytes}."
                )
            staging = Path(tempfile.mkdtemp(prefix=f".{destination.name}.restore-", dir=parent))
            staging_info = staging.lstat()
            if _is_link_or_reparse_point(staging_info) or not stat.S_ISDIR(staging_info.st_mode):
                raise BackupError("Временный каталог восстановления имеет неподдерживаемый тип.")
            staging_identity = _require_path_identity(staging_info, "временный каталог восстановления")
            # Recheck the owned root and every existing parent component before path operations.
            for relative in sorted(expected_directories, key=lambda value: (value.count("/"), value)):
                _verify_staging_path(staging, staging_identity, relative)
                safe_path = _safe_relative_path(relative)
                directory = staging.joinpath(*safe_path.parts)
                if descriptor_staging_io:
                    directory_fd = _open_staging_directory_fd(
                        staging, staging_identity, relative, create_missing=True
                    )
                    os.close(directory_fd)
                else:
                    directory.mkdir(parents=True, exist_ok=True)
                _verify_staging_path(staging, staging_identity, relative, leaf_type="directory")
            for relative, info in expected_files.items():
                _verify_staging_path(staging, staging_identity, relative)
                safe_path = _safe_relative_path(relative)
                target = staging.joinpath(*safe_path.parts)
                item = file_items[relative]
                if descriptor_staging_io:
                    parent_relative = PurePosixPath(relative).parent.as_posix()
                    if parent_relative == ".":
                        parent_relative = ""
                    parent_fd = _open_staging_directory_fd(
                        staging, staging_identity, parent_relative, create_missing=True
                    )
                    file_fd = -1
                    try:
                        create_flags = (
                            os.O_WRONLY
                            | os.O_CREAT
                            | os.O_EXCL
                            | getattr(os, "O_BINARY", 0)
                            | getattr(os, "O_NOFOLLOW", 0)
                        )
                        file_fd = os.open(
                            safe_path.name, create_flags, 0o600, dir_fd=parent_fd
                        )
                        opened_file_info = os.fstat(file_fd)
                        if _is_link_or_reparse_point(opened_file_info) or not stat.S_ISREG(opened_file_info.st_mode):
                            raise BackupError(f"Файл staging имеет неподдерживаемый тип: {relative}")
                        with archive.open(info, "r") as source_stream:
                            duplicate_fd = os.dup(file_fd)
                            try:
                                target_stream = os.fdopen(duplicate_fd, "wb")
                            except BaseException:
                                os.close(duplicate_fd)
                                raise
                            with target_stream:
                                size, digest = _hash_stream(
                                    source_stream, target_stream, max_bytes=item["size"]
                                )
                        if "mode" in item and "mtime_ns" in item:
                            _apply_metadata(target, item, descriptor=file_fd)
                        current_file_info = os.stat(
                            safe_path.name, dir_fd=parent_fd, follow_symlinks=False
                        )
                        final_file_info = os.fstat(file_fd)
                        expected_file_identity = (opened_file_info.st_dev, opened_file_info.st_ino)
                        if (
                            _is_link_or_reparse_point(current_file_info)
                            or not stat.S_ISREG(current_file_info.st_mode)
                            or (current_file_info.st_dev, current_file_info.st_ino) != expected_file_identity
                            or (final_file_info.st_dev, final_file_info.st_ino) != expected_file_identity
                        ):
                            raise BackupError(f"Файл staging был заменён во время записи: {relative}")
                    finally:
                        close_error = _close_descriptors_once((file_fd, parent_fd))
                        if close_error is not None:
                            active_error = sys.exc_info()[1]
                            if active_error is not None:
                                raise BackupError(
                                    f"Не удалось закрыть дескрипторы staging для файла "
                                    f"{relative}: {close_error}; исходная ошибка: {active_error}"
                                ) from active_error
                            raise BackupError(
                                f"Не удалось закрыть дескрипторы staging для файла "
                                f"{relative}: {close_error}"
                            ) from close_error
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    _verify_staging_path(staging, staging_identity, relative)
                    with archive.open(info, "r") as source_stream, target.open("xb") as target_stream:
                        size, digest = _hash_stream(
                            source_stream, target_stream, max_bytes=item["size"]
                        )
                    if "mode" in item and "mtime_ns" in item:
                        _verify_staging_path(staging, staging_identity, relative, leaf_type="file")
                        _apply_metadata(target, item)
                _verify_staging_path(staging, staging_identity, relative, leaf_type="file")
                if size != item["size"] or digest != item["sha256"].lower():
                    raise BackupError(f"Проверка файла во время восстановления не пройдена: {relative}")
            # Apply directory metadata last so child creation does not alter directory mtimes.
            for relative in sorted(expected_directories, key=lambda value: (value.count("/"), value), reverse=True):
                _verify_staging_path(staging, staging_identity, relative, leaf_type="directory")
                item = directory_items.get(relative)
                if item is not None:
                    directory_path = staging.joinpath(*_safe_relative_path(relative).parts)
                    if descriptor_staging_io:
                        directory_fd = _open_staging_directory_fd(
                            staging, staging_identity, relative
                        )
                        try:
                            _apply_metadata(directory_path, item, descriptor=directory_fd)
                        finally:
                            os.close(directory_fd)
                    else:
                        _apply_metadata(directory_path, item)
            if "root_metadata" in manifest:
                _verify_staging_identity(staging, staging_identity)
                if descriptor_staging_io:
                    root_fd = _open_staging_directory_fd(staging, staging_identity, "")
                    try:
                        _apply_metadata(staging, manifest["root_metadata"], descriptor=root_fd)
                    finally:
                        os.close(root_fd)
                else:
                    _apply_metadata(staging, manifest["root_metadata"])
        if staging is None or staging_identity is None:
            raise BackupError("Не удалось подготовить временный каталог восстановления.")
        # Revalidate after metadata changes and immediately before publication.
        _verify_staging_identity(staging, staging_identity)
        # The no-replace primitive closes the race between checking the target
        # and publishing staging. A plain POSIX rename could replace an empty
        # directory created by another process in that interval.
        try:
            _publish_directory_noreplace(staging, destination)
        except FileExistsError as exc:
            raise BackupError(
                f"Каталог назначения появился во время восстановления: {destination}"
            ) from exc
    except BaseException as original_error:
        # A signal can arrive after the atomic rename has committed but before
        # Python returns from the publication call. Compare directory identity
        # so the operator is not told that a completed restore is missing.
        if staging_identity is not None:
            try:
                published_info = destination.lstat()
            except OSError:
                published_info = None
            if (
                published_info is not None
                and not _is_link_or_reparse_point(published_info)
                and stat.S_ISDIR(published_info.st_mode)
                and (published_info.st_dev, published_info.st_ino) == staging_identity
            ):
                raise BackupError(
                    f"Восстановление уже опубликовано: {destination}. "
                    f"После публикации поступило прерывание или ошибка: {original_error}"
                ) from original_error
        # KeyboardInterrupt/SystemExit must not leave a partially extracted staging tree.
        if staging is not None and (
            staging_identity is None
            or not _cleanup_staging(staging, staging_identity)
        ):
            raise BackupError(
                f"Восстановление не завершено; временный каталог не удалось удалить: "
                f"{staging}. Исходная ошибка: {original_error}"
            ) from original_error
        raise
    return destination


def _file_identity(path: Path) -> tuple[int, int, int, int, int]:
    info = path.stat(follow_symlinks=False)
    if _is_link_or_reparse_point(info) or not stat.S_ISREG(info.st_mode):
        raise BackupError(f"Ожидался обычный файл архива без ссылок и reparse points: {path.name}")
    identity = _require_path_identity(info, f"ZIP-файл {path.name}")
    return (*identity, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _file_identity_at(
    directory_fd: int, name: str
) -> tuple[int, int, int, int, int]:
    try:
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    except OSError as exc:
        raise BackupError(
            f"Не удалось проверить архив в открытом каталоге хранения: {name}: {exc}"
        ) from exc
    if _is_link_or_reparse_point(info) or not stat.S_ISREG(info.st_mode):
        raise BackupError(f"Ожидался обычный ZIP-файл без ссылок: {name}")
    identity = _require_path_identity(info, f"ZIP-файл {name}")
    return (
        *identity,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def prune_backups(directory: Path, keep: int, apply: bool = False) -> dict[str, Any]:
    if keep < 1:
        raise BackupError("Параметр --keep должен быть не меньше 1.")
    if apply and sys.platform == "win32":
        raise BackupError(
            "Безопасное удаление старых архивов на Windows временно недоступно: "
            "handle-relative удаление файлов ещё не реализовано. Используйте "
            "dry-run без --apply для предварительного просмотра."
        )
    directory = directory.expanduser()
    _reject_reparse_path_components(directory, "Каталог резервных копий")
    try:
        directory_info = directory.lstat()
    except OSError as exc:
        raise BackupError(f"Не удалось проверить каталог резервных копий: {exc}") from exc
    if _is_link_or_reparse_point(directory_info) or not stat.S_ISDIR(directory_info.st_mode):
        raise BackupError("Каталог резервных копий должен быть обычным каталогом, не ссылкой или reparse point.")
    directory_identity = _require_path_identity(directory_info, "каталог резервных копий")
    try:
        directory = directory.resolve(strict=True)
        resolved_info = directory.lstat()
    except OSError as exc:
        raise BackupError(f"Не удалось открыть каталог резервных копий: {exc}") from exc
    if (
        _is_link_or_reparse_point(resolved_info)
        or not stat.S_ISDIR(resolved_info.st_mode)
        or (resolved_info.st_dev, resolved_info.st_ino) != directory_identity
    ):
        raise BackupError("Каталог резервных копий был заменён во время проверки пути.")

    directory_fd: int | None = None
    if os.name == "posix":
        if (
            not getattr(os, "O_DIRECTORY", 0)
            or not getattr(os, "O_NOFOLLOW", 0)
            or os.open not in os.supports_dir_fd
            or os.stat not in os.supports_dir_fd
            or os.stat not in os.supports_follow_symlinks
            or os.unlink not in os.supports_dir_fd
            or os.scandir not in os.supports_fd
        ):
            raise BackupError(
                "Эта POSIX-система не поддерживает безопасную ротацию через "
                "directory descriptors; --apply/проверка отменены."
            )
        flags = (
            os.O_RDONLY
            | os.O_DIRECTORY
            | os.O_NOFOLLOW
            | getattr(os, "O_CLOEXEC", 0)
        )
        try:
            directory_fd = os.open(directory, flags)
            opened_info = os.fstat(directory_fd)
        except OSError as exc:
            if directory_fd is not None:
                closing_fd = directory_fd
                directory_fd = None
                try:
                    os.close(closing_fd)
                except OSError:
                    # close() may have released the fd before reporting an error.
                    # Never retry it or mask the primary open/fstat failure.
                    pass
            raise BackupError(
                f"Не удалось безопасно открыть каталог резервных копий: {exc}"
            ) from exc
        if (
            _is_link_or_reparse_point(opened_info)
            or not stat.S_ISDIR(opened_info.st_mode)
            or (opened_info.st_dev, opened_info.st_ino) != directory_identity
        ):
            closing_fd = directory_fd
            directory_fd = None
            try:
                os.close(closing_fd)
            except OSError:
                # Preserve the identity mismatch; the descriptor state is ambiguous.
                pass
            raise BackupError(
                "Каталог резервных копий был заменён при открытии для ротации."
            )

    try:
        return _prune_backups_in_directory(
            directory, keep, apply, directory_identity, directory_fd
        )
    finally:
        if directory_fd is not None:
            try:
                os.close(directory_fd)
            except OSError:
                pass


def _prune_backups_in_directory(
    directory: Path,
    keep: int,
    apply: bool,
    directory_identity: tuple[int, int],
    directory_fd: int | None,
) -> dict[str, Any]:
    def verify_backup_directory() -> None:
        try:
            current_info = directory.lstat()
        except OSError as exc:
            raise BackupError(f"Каталог резервных копий стал недоступен: {exc}") from exc
        if (
            _is_link_or_reparse_point(current_info)
            or not stat.S_ISDIR(current_info.st_mode)
            or (current_info.st_dev, current_info.st_ino) != directory_identity
        ):
            raise BackupError("Каталог резервных копий был заменён во время ротации.")
        if directory_fd is not None:
            opened_info = os.fstat(directory_fd)
            if (
                _is_link_or_reparse_point(opened_info)
                or not stat.S_ISDIR(opened_info.st_mode)
                or (opened_info.st_dev, opened_info.st_ino) != directory_identity
            ):
                raise BackupError(
                    "Открытый каталог резервных копий изменил identity во время ротации."
                )

    verified: list[tuple[datetime, Path, tuple[int, int, int, int, int]]] = []
    skipped: list[str] = []
    verify_backup_directory()
    try:
        if directory_fd is not None:
            with os.scandir(directory_fd) as entries:
                candidate_names = sorted(entry.name for entry in entries)
        else:
            candidate_names = sorted(item.name for item in directory.iterdir())
    except OSError as exc:
        raise BackupError(f"Не удалось прочитать каталог резервных копий: {exc}") from exc
    verify_backup_directory()

    for candidate_name in candidate_names:
        verify_backup_directory()
        candidate = directory / candidate_name
        if candidate.suffix.lower() != ".zip":
            continue
        try:
            identity_before = (
                _file_identity_at(directory_fd, candidate_name)
                if directory_fd is not None
                else _file_identity(candidate)
            )
            manifest = (
                verify_archive(candidate, directory_fd=directory_fd)
                if directory_fd is not None
                else verify_archive(candidate)
            )
            verify_backup_directory()
            identity_after = (
                _file_identity_at(directory_fd, candidate_name)
                if directory_fd is not None
                else _file_identity(candidate)
            )
            if identity_before != identity_after:
                raise BackupError("Архив изменился во время проверки.")
            created = _parse_utc_timestamp(manifest["created_utc"])
            verified.append((created, candidate, identity_after))
        except (BackupError, OSError, KeyError, TypeError, ValueError):
            # A failed archive check can coincide with replacement of the
            # storage directory. Do not misreport that path change as merely
            # one corrupt archive, especially when this is the last candidate.
            verify_backup_directory()
            skipped.append(candidate_name)

    verified.sort(key=lambda item: (item[0], item[1].name), reverse=True)
    obsolete = verified[keep:]
    removed: list[str] = []
    if apply:
        for _, candidate, expected_identity in obsolete:
            try:
                verify_backup_directory()
                # Recheck the exact archive in the held directory immediately before deletion.
                current_identity = (
                    _file_identity_at(directory_fd, candidate.name)
                    if directory_fd is not None
                    else _file_identity(candidate)
                )
                if current_identity != expected_identity:
                    raise BackupError("Архив был заменён после составления плана ротации.")
                if directory_fd is not None:
                    verify_archive(candidate, directory_fd=directory_fd)
                    if _file_identity_at(directory_fd, candidate.name) != expected_identity:
                        raise BackupError("Архив был заменён во время повторной проверки.")
                else:
                    verify_archive(candidate)
                    if _file_identity(candidate) != expected_identity:
                        raise BackupError("Архив был заменён во время повторной проверки.")
                verify_backup_directory()
                if directory_fd is not None:
                    # The name is resolved only inside the directory originally
                    # opened and verified above; a replacement at the old path
                    # cannot redirect this unlink to another directory.
                    os.unlink(candidate.name, dir_fd=directory_fd)
                else:
                    candidate.unlink()
                removed.append(candidate.name)
            except (BackupError, OSError):
                skipped.append(candidate.name)

    return {
        "verified_count": len(verified),
        "kept": [path.name for _, path, _ in verified[:keep]],
        "would_remove": [path.name for _, path, _ in obsolete],
        "removed": removed,
        "skipped": skipped,
        "applied": apply,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Резервное копирование остановленного сервера THERIAN.")
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup", help="Создать offline backup.")
    backup.add_argument("--source", type=Path, required=True)
    backup.add_argument("--output", type=Path, required=True)
    backup.add_argument("--server-stopped", action="store_true", help="Подтвердить, что Paper полностью остановлен.")
    backup.add_argument("--exclude", action="append", default=[], metavar="GLOB", help="Дополнительный glob исключения (можно повторять).")
    verify = commands.add_parser("verify", help="Проверить ZIP, manifest и SHA-256.")
    verify.add_argument("--archive", type=Path, required=True)
    restore = commands.add_parser("restore", help="Восстановить архив в новый каталог.")
    restore.add_argument("--archive", type=Path, required=True)
    restore.add_argument("--destination", type=Path, required=True)
    prune = commands.add_parser("prune", help="Показать или удалить старые проверенные архивы.")
    prune.add_argument("--directory", type=Path, required=True)
    prune.add_argument("--keep", type=int, required=True, help="Сколько последних проверенных архивов сохранить.")
    prune.add_argument("--apply", action="store_true", help="Фактически удалить старые проверенные архивы; без флага только показать план.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "backup":
            manifest = create_backup(args.source, args.output, args.exclude, args.server_stopped)
            print(f"Резервная копия создана: {args.output}")
            print(f"Файлов: {manifest['file_count']}; схема manifest: {manifest['schema_version']}")
        elif args.command == "verify":
            manifest = verify_archive(args.archive)
            print(f"Проверка пройдена: {args.archive}")
            print(f"Файлов: {manifest['file_count']}; создано (UTC): {manifest['created_utc']}")
        elif args.command == "restore":
            target = restore_backup(args.archive, args.destination)
            print(f"Восстановление завершено: {target}")
        elif args.command == "prune":
            result = prune_backups(args.directory, args.keep, args.apply)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (BackupError, OSError, zipfile.BadZipFile) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
