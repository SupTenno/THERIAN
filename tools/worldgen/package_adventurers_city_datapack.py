#!/usr/bin/env python3
"""Package the Adventurers City skeleton and northern quarter as a Minecraft Java datapack.

Usage:
  python tools/worldgen/package_adventurers_city_datapack.py --pack-format <FORMAT> --out build/therian_city_datapack

Copy the resulting folder into <test-world>/datapacks, run /reload, then:
  /function therian:adventurers_city_skeleton
  /function therian:adventurers_north_quarter

Execute both functions from the same south-west city ground-level origin.
Only use a disposable test world: these functions replace blocks.
"""
from __future__ import annotations
import argparse
import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GENERATORS = {
    "adventurers_city_skeleton": ROOT / "tools" / "worldgen" / "build_adventurers_city.py",
    "adventurers_north_quarter": ROOT / "tools" / "worldgen" / "build_adventurers_quarter.py",
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("build/therian_city_datapack"))
    parser.add_argument("--pack-format", type=int, required=True,
                        help="Datapack format for the exact target Minecraft release")
    args = parser.parse_args()

    out = args.out
    function_dir = out / "data" / "therian" / "function"
    function_dir.mkdir(parents=True, exist_ok=True)

    for function_name, generator_path in GENERATORS.items():
        namespace = runpy.run_path(str(generator_path))
        function_text = namespace["build"]()
        target = function_dir / f"{function_name}.mcfunction"
        target.write_text(function_text, encoding="utf-8")
        print(f"{target}: {len(function_text.splitlines())} commands")

    pack = {
        "pack": {
            "pack_format": args.pack_format,
            "description": "THERIAN Adventurers City + northern quarter test build — disposable world only"
        }
    }
    (out / "pack.mcmeta").write_text(
        json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Datapack written: {out}")
    print("Install only in a disposable test world. Pack format is supplied explicitly.")
    print("Run both functions from the same south-west city ground-level origin.")
    print("Minecraft runtime and target-version compatibility are not verified by packaging.")


if __name__ == "__main__":
    main()
