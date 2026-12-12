#!/usr/bin/env python3
"""Block-aware generator for the THERIAN northern expedition quarter.

Coordinates are local to the south-west city origin. The build is intended for
a disposable flat test world; all fill/setblock commands are relative to the
function execution position.
"""
from pathlib import Path
import argparse

QUARTER = (78, 28, 108, 55)
BUILDINGS = [
    ("guild", 80, 30, 92, 44),
    ("registry", 96, 30, 102, 36),
    ("supply", 96, 40, 102, 46),
]
MAX_FILL_VOLUME = 32768


def fill(x1, y1, z1, x2, y2, z2, block):
    volume = (abs(x2-x1)+1) * (abs(y2-y1)+1) * (abs(z2-z1)+1)
    if volume > MAX_FILL_VOLUME:
        raise ValueError(f"fill volume {volume} exceeds vanilla limit")
    return f"fill ~{x1} ~{y1} ~{z1} ~{x2} ~{y2} ~{z2} {block}"


def setblock(x, y, z, block):
    return f"setblock ~{x} ~{y} ~{z} {block}"


def overlaps(a, b):
    return not (a[3] < b[1] or b[3] < a[1] or a[4] < b[2] or b[4] < a[2])


def validate_layout():
    qx1, qz1, qx2, qz2 = QUARTER
    for name, x1, z1, x2, z2 in BUILDINGS:
        if x1 < qx1 or z1 < qz1 or x2 > qx2 or z2 > qz2:
            raise ValueError(f"{name} outside northern expedition zone")
    for i, a in enumerate(BUILDINGS):
        for b in BUILDINGS[i+1:]:
            if overlaps(a, b):
                raise ValueError(f"overlap: {a[0]} / {b[0]}")


def guild(c):
    # Main hall: 13 x 15 footprint. Floor is Y=0; clear interior is Y=1..4.
    x1, x2, z1, z2 = 80, 92, 30, 44
    c.append(fill(x1, 0, z1, x2, 0, z2, "minecraft:stone_bricks"))
    # Perimeter walls, not a solid cuboid subsequently hollowed out.
    c.extend([
        fill(x1, 1, z1, x2, 4, z1, "minecraft:spruce_planks"),
        fill(x1, 1, z2, x2, 4, z2, "minecraft:spruce_planks"),
        fill(x1, 1, z1+1, x1, 4, z2-1, "minecraft:spruce_planks"),
        fill(x2, 1, z1+1, x2, 4, z2-1, "minecraft:spruce_planks"),
    ])
    # Timber frame: corners and intermediate posts create facade rhythm.
    for x in (80, 84, 88, 92):
        for z in (30, 44):
            c.append(fill(x, 1, z, x, 5, z, "minecraft:stripped_spruce_log"))
    for z in (30, 35, 39, 44):
        for x in (80, 92):
            c.append(fill(x, 1, z, x, 5, z, "minecraft:stripped_spruce_log"))
    # Three-block-wide open entrance; a timber lintel sits above it.
    c.append(fill(85, 1, 44, 87, 3, 44, "minecraft:air"))
    c.append(fill(85, 4, 44, 87, 4, 44, "minecraft:spruce_planks"))
    # Two 2-high window openings, filled with glass panes.
    for x in (82, 90):
        c.append(fill(x, 2, 30, x, 3, 30, "minecraft:glass_pane"))
        c.append(fill(x, 2, 44, x, 3, 44, "minecraft:glass_pane"))
    # Side windows face the public approach and prevent blank long walls.
    for z in (34, 40):
        c.append(fill(80, 2, z, 80, 3, z, "minecraft:glass_pane"))
        c.append(fill(92, 2, z, 92, 3, z, "minecraft:glass_pane"))
    # Gable roof: one stair block per horizontal step, with real stair states.
    # West slope rises eastward; east slope mirrors it. One-block eaves.
    for step in range(7):
        y = 5 + step
        west_x = 79 + step
        east_x = 93 - step
        c.append(fill(west_x, y, 29, west_x, y, 45,
                      "minecraft:dark_oak_stairs[facing=east,half=bottom,shape=straight,waterlogged=false]"))
        c.append(fill(east_x, y, 29, east_x, y, 45,
                      "minecraft:dark_oak_stairs[facing=west,half=bottom,shape=straight,waterlogged=false]"))
    # Ridge cap, continuous along the building depth.
    c.append(fill(86, 12, 29, 86, 12, 45, "minecraft:dark_oak_slab[type=top,waterlogged=false]"))
    # Gable end infill closes triangular roof ends; windows are intentionally small.
    for step in range(1, 7):
        y = 5 + step
        c.append(fill(86-step, y, 30, 86-step, y, 30, "minecraft:spruce_planks"))
        c.append(fill(86+step, y, 30, 86+step, y, 30, "minecraft:spruce_planks"))
        c.append(fill(86-step, y, 44, 86-step, y, 44, "minecraft:spruce_planks"))
        c.append(fill(86+step, y, 44, 86+step, y, 44, "minecraft:spruce_planks"))
    # Functional interior: counter and notice board leave a 2-block circulation lane.
    c.extend([
        fill(82, 1, 33, 84, 1, 33, "minecraft:barrel"),
        fill(89, 2, 31, 90, 3, 31, "minecraft:oak_planks"),
        setblock(86, 1, 35, "minecraft:lantern[hanging=false]"),
        setblock(86, 1, 39, "minecraft:lantern[hanging=false]"),
    ])


def pavilion(c):
    # 7 x 7 open-sided registration shelter; four supports, slab roof.
    c.append(fill(96, 0, 30, 102, 0, 36, "minecraft:stone_bricks"))
    for x, z in ((96,30), (102,30), (96,36), (102,36)):
        c.append(fill(x, 1, z, x, 4, z, "minecraft:stripped_spruce_log"))
    c.append(fill(95, 5, 29, 103, 5, 37, "minecraft:spruce_planks"))
    c.append(fill(96, 6, 30, 102, 6, 36,
                  "minecraft:spruce_slab[type=bottom,waterlogged=false]"))
    c.extend([
        setblock(98, 1, 34, "minecraft:barrel"),
        setblock(99, 1, 35, "minecraft:oak_sign[rotation=8]"),
        setblock(99, 5, 33, "minecraft:lantern[hanging=true]"),
    ])


def warehouse(c):
    # 7 x 7 store with a 3-wide, 3-high loading opening on the south side.
    c.append(fill(96, 0, 40, 102, 0, 46, "minecraft:stone_bricks"))
    c.extend([
        fill(96, 1, 40, 102, 4, 40, "minecraft:spruce_planks"),
        fill(96, 1, 41, 96, 4, 45, "minecraft:spruce_planks"),
        fill(102, 1, 41, 102, 4, 45, "minecraft:spruce_planks"),
        fill(96, 1, 46, 102, 4, 46, "minecraft:spruce_planks"),
    ])
    # Corner posts and loading bay; 3-block clear width and 3-block height.
    for x, z in ((96,40), (102,40), (96,46), (102,46)):
        c.append(fill(x, 1, z, x, 5, z, "minecraft:stripped_spruce_log"))
    c.append(fill(98, 1, 40, 100, 3, 40, "minecraft:air"))
    c.append(fill(98, 4, 40, 100, 4, 40, "minecraft:spruce_planks"))
    # Low pitched gable roof, 1:1 stair profile, ridge along north-south axis.
    for step in range(4):
        y = 5 + step
        west_x = 95 + step
        east_x = 103 - step
        c.append(fill(west_x, y, 39, west_x, y, 47,
                      "minecraft:spruce_stairs[facing=east,half=bottom,shape=straight,waterlogged=false]"))
        c.append(fill(east_x, y, 39, east_x, y, 47,
                      "minecraft:spruce_stairs[facing=west,half=bottom,shape=straight,waterlogged=false]"))
    c.append(fill(99, 8, 39, 99, 8, 47,
                  "minecraft:spruce_slab[type=top,waterlogged=false]"))
    c.extend([
        setblock(97, 1, 43, "minecraft:barrel"),
        setblock(101, 1, 43, "minecraft:barrel"),
        setblock(99, 1, 45, "minecraft:barrel"),
    ])


def build():
    validate_layout()
    commands = [
        "# THERIAN northern expedition quarter v0.3",
        "# Local coordinates from the south-west city origin.",
        "# TEST ONLY: run in a disposable flat world; origin must be city SW corner.",
        "# Floors Y=0; guild clear interior Y=1..4; no player-sized passage below 2 blocks.",
    ]
    guild(commands)
    pavilion(commands)
    warehouse(commands)
    return "\n".join(commands) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="build/therian_adventurers_quarter_v03.mcfunction")
    args = parser.parse_args()
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    result = build()
    target.write_text(result, encoding="utf-8")
    print(f"Wrote {target}: {len(result.splitlines())} commands")
    print("PASS: footprints fit zone; fill volumes within vanilla command limit")
    print("WARNING: generated commands still require execution in Minecraft for visual/runtime QA")


if __name__ == "__main__":
    main()
