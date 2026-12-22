"""Crash-safe atomic replacement for individual generated files."""
from __future__ import annotations
import os
import stat
import tempfile
from pathlib import Path
from typing import BinaryIO, Callable

def atomic_write(path: Path, writer: Callable[[BinaryIO], None]) -> None:
    """Write beside the destination, fsync, then atomically replace it.

    This is a per-file guarantee, not a transaction across multiple outputs.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            try:
                output_mode = stat.S_IMODE(path.stat().st_mode)
            except FileNotFoundError:
                output_mode = 0o644
            os.chmod(temporary, output_mode)
            writer(stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            temporary.unlink(missing_ok=True)
        finally:
            raise

def atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    payload = content.encode(encoding)
    atomic_write(path, lambda stream: stream.write(payload))
