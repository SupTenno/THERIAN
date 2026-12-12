#!/usr/bin/env python3
"""Package the Adventurers City skeleton as a Minecraft Java datapack.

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

ROOT = Path(__file__).resolve().parents[2]
GENERATOR = ROOT / "tools" / "worldgen" / "build_adventurers_city.py"

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("build/therian_city_datapack"))\n    parser.add_argument("--pack-format", type=int, required=True, help="Datapack format for the exact target Minecraft release")
    args = parser.parse_args()
    namespace = runpy.run_path(str(GENERATOR))
    function_text = namespace["build"]()
    out = args.out
    function_path = out / "data" / "therian" / "function" / "adventurers_city_skeleton.mcfunction"
    function_path.parent.mkdir(parents=True, exist_ok=True)
    function_path.write_text(function_text, encoding="utf-8")
    pack = {"pack": {"pack_format": args.pack_format, "description": "THERIAN Adventurers City test skeleton — disposable test world only"}}
    (out / "pack.mcmeta").write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Datapack written: {out}")
    print(f"Function commands: {len(function_text.splitlines())}")
    print("Install only in a disposable test world. Pack format was supplied explicitly for the target release.")

if __name__ == "__main__":
    main()
