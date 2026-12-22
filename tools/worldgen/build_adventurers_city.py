#!/usr/bin/env python3
"""Generate a Minecraft Java .mcfunction for the THERIAN Adventurers City test skeleton.

Run:
  python tools/worldgen/build_adventurers_city.py
Then copy the generated function into a datapack and execute it while standing
at the south-west ground-level origin of a FLAT, DISPOSABLE test plot.

The function uses relative coordinates (~) and intentionally overwrites blocks
inside its footprint. Never run it in a valuable survival world.
"""
from pathlib import Path
import argparse

def fill(x1, y1, z1, x2, y2, z2, block):
    return f"fill ~{x1} ~{y1} ~{z1} ~{x2} ~{y2} ~{z2} {block}"

def build():
    c = []
    # Ground surface and perimeter walls; gates remain open in the cardinal directions.
    c.append("# THERIAN Adventurers City skeleton v0.1 — relative origin at SW ground corner")
    c.append("# TEST ONLY: this function overwrites blocks in a 240x240 footprint.")
    # Four perimeter wall segments with four 9-block gate openings.
    c += [
        fill(8,1,8,115,6,11,"minecraft:stone_bricks"),
        fill(125,1,8,232,6,11,"minecraft:stone_bricks"),
        fill(8,1,229,115,6,232,"minecraft:stone_bricks"),
        fill(125,1,229,232,6,232,"minecraft:stone_bricks"),
        fill(8,1,11,11,6,115,"minecraft:stone_bricks"),
        fill(8,1,125,11,6,229,"minecraft:stone_bricks"),
        fill(229,1,11,232,6,115,"minecraft:stone_bricks"),
        fill(229,1,125,232,6,229,"minecraft:stone_bricks"),
    ]
    # Gate towers / simple gate frames.
    for gx,gz in [(120,8),(232,120),(120,232),(8,120)]:
        if gx == 120:
            c += [fill(gx-5,1,gz-2,gx-4,8,gz+2,"minecraft:stone_bricks"),
                  fill(gx+4,1,gz-2,gx+5,8,gz+2,"minecraft:stone_bricks")]
        else:
            c += [fill(gx-2,1,gz-5,gx+2,8,gz-4,"minecraft:stone_bricks"),
                  fill(gx-2,1,gz+4,gx+2,8,gz+5,"minecraft:stone_bricks")]
    # Main roads, 9 blocks wide, connecting all four gates through the plaza.
    c += [
        fill(116,0,12,124,0,228,"minecraft:coarse_dirt"),
        fill(12,0,116,228,0,124,"minecraft:coarse_dirt"),
    ]
    # Secondary diagonal connections, deliberately short and legible.
    c += [
        fill(40,0,40,72,0,44,"minecraft:gravel"),
        fill(68,0,40,72,0,72,"minecraft:gravel"),
        fill(168,0,40,200,0,44,"minecraft:gravel"),
        fill(168,0,40,172,0,72,"minecraft:gravel"),
        fill(40,0,196,72,0,200,"minecraft:gravel"),
        fill(68,0,168,72,0,200,"minecraft:gravel"),
        fill(168,0,196,200,0,200,"minecraft:gravel"),
        fill(168,0,168,172,0,200,"minecraft:gravel"),
    ]
    # Circular plaza: rasterized circle radius 22, paved by horizontal strips.
    radius = 22
    for z in range(120-radius,120+radius+1):
        dx = int((radius*radius - (z-120)*(z-120))**0.5)
        c.append(fill(120-dx,0,z,120+dx,0,z,"minecraft:stone_bricks"))
    # Inner ring and central marker.
    for z in range(110,131):
        dx = int((10*10 - (z-120)*(z-120))**0.5) if abs(z-120)<=10 else 0
        if dx:
            c.append(fill(120-dx,0,z,120+dx,0,z,"minecraft:polished_andesite"))
    c.append(fill(117,0,117,123,0,123,"minecraft:water"))
    # Courtyard footprints (simple low walls, not full buildings).
    footprints = [
        (28,30,66,58),(78,28,108,55),(132,28,164,56),(174,32,210,60),
        (28,78,58,108),(182,78,212,108),(28,132,58,164),(182,132,212,164),
        (30,178,62,210),(78,185,108,212),(132,185,164,212),(178,178,210,210)
    ]
    for x1,z1,x2,z2 in footprints:
        c.append(fill(x1,0,z1,x2,0,z2,"minecraft:oak_planks"))
        c.append(fill(x1,1,z1,x2,2,z1,"minecraft:stone_bricks"))
        c.append(fill(x1,1,z2,x2,2,z2,"minecraft:stone_bricks"))
        c.append(fill(x1,1,z1,x1,2,z2,"minecraft:stone_bricks"))
        c.append(fill(x2,1,z1,x2,2,z2,"minecraft:stone_bricks"))
    # Connect the northern expedition quarter to the north-south main street.
    c.append(fill(108,1,38,108,2,42,"minecraft:air"))
    c.append(fill(108,0,38,116,0,42,"minecraft:gravel"))
    return "\n".join(c) + "\n"

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", default="build/therian_adventurers_city_skeleton.mcfunction")
    args = p.parse_args()
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    content = build()
    target.write_text(content, encoding="utf-8")
    print(f"Wrote {target} ({len(content.splitlines())} commands)")
    print("WARNING: run only in a disposable flat test world; this overwrites the footprint.")

if __name__ == "__main__":
    main()
