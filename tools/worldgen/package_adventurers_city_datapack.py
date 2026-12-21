#!/usr/bin/env python3
"""Package the Adventurers City skeleton as a Minecraft Java 1.21.11 datapack.

Usage:
  python tools/worldgen/package_adventurers_city_datapack.py --out build/therian_city_datapack

Copy the resulting folder into <test-world>/datapacks, run /reload, then
execute /function therian:adventurers_city_skeleton from the SW ground origin.
Only use a disposable flat test world: the function replaces blocks.
"""
from __future__ import annotations

import argparse
import json
import runpy
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
GENERATOR = ROOT / "tools" / "worldgen" / "build_adventurers_city.py"
DATAPACK_FORMAT = [94, 1]
DESCRIPTION = (
    "THERIAN Adventurers City test skeleton — disposable test world only"
)


def build_pack(out: Path, function_text: str) -> int:
    """Write a versioned datapack and return the number of function commands."""
    if not isinstance(function_text, str) or not function_text.strip():
        raise ValueError("City generator returned an empty function")

    function_path = (
        out / "data" / "therian" / "function"
        / "adventurers_city_skeleton.mcfunction"
    )
    function_path.parent.mkdir(parents=True, exist_ok=True)
    function_path.write_text(function_text, encoding="utf-8")

    metadata: dict[str, Any] = {
        "pack": {
            "description": DESCRIPTION,
            "min_format": DATAPACK_FORMAT,
            "max_format": DATAPACK_FORMAT,
        }
    }
    (out / "pack.mcmeta").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return len(function_text.splitlines())


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the THERIAN city test datapack for Minecraft 1.21.11."
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("build/therian_city_datapack"),
        help="Output directory (default: build/therian_city_datapack)",
    )
    args = parser.parse_args()

    if not GENERATOR.is_file():
        parser.error(f"City generator not found: {GENERATOR}")

    namespace = runpy.run_path(str(GENERATOR))
    build = namespace.get("build")
    if not callable(build):
        raise RuntimeError(f"Generator does not expose build(): {GENERATOR}")

    command_count = build_pack(args.out, build())
    print(f"Datapack written: {args.out}")
    print(f"Function commands: {command_count}")
    print("Datapack format: 94.1 (Minecraft Java 1.21.11)")
    print(
        "Install only in a disposable test world. "
        "The generated function replaces blocks in its footprint."
    )


if __name__ == "__main__":
    main()
