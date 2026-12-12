#!/usr/bin/env python3
"""Build the first block-level Adventurers Quarter for THERIAN.

Coordinates are local to the city's south-west origin. Run only in a disposable
flat test world. This function modifies the three building footprints only.
"""
from pathlib import Path
import argparse

# Inclusive local-coordinate footprints: (name, x1, z1, x2, z2)
BUILDINGS = [
    ("guild", 32, 34, 46, 50),       # 15 x 17
    ("registry", 50, 34, 58, 42),    # 9 x 9
    ("supply", 50, 46, 58, 53),      # 9 x 8
]
QUARTER = (28, 30, 66, 58)

def fill(a, b, c, d, e, f, block):
    return f"fill ~{a} ~{b} ~{c} ~{d} ~{e} ~{f} {block}"

def setblock(x, y, z, block):
    return f"setblock ~{x} ~{y} ~{z} {block}"

def overlaps(a, b):
    return not (a[3] < b[1] or b[3] < a[1] or a[4] < b[2] or b[4] < a[2])

def validate_layout():
    qx1, qz1, qx2, qz2 = QUARTER
    for name, x1, z1, x2, z2 in BUILDINGS:
        if x1 < qx1 or z1 < qz1 or x2 > qx2 or z2 > qz2:
            raise ValueError(f"{name} lies outside quarter boundary")
    for i, a in enumerate(BUILDINGS):
        for b in BUILDINGS[i + 1:]:
            if overlaps(a, b):
                raise ValueError(f"Building footprints overlap: {a[0]} / {b[0]}")

def solid_building(c, x1, z1, x2, z2, wall, foundation, roof, height=5):
    # Floor and one-block stone plinth.
    c.append(fill(x1, 0, z1, x2, 0, z2, foundation))
    c.append(fill(x1, 1, z1, x2, height, z2, wall))
    # Hollow interior.
    c.append(fill(x1+1, 1, z1+1, x2-1, height-1, z2-1, "minecraft:air"))
    # Timber corner posts.
    for x in (x1, x2):
        for z in (z1, z2):
            c.append(fill(x, 1, z, x, height, z, "minecraft:stripped_spruce_log"))
    # Entrance: centered on south wall, 3 blocks wide and 2 high.
    mid = (x1 + x2) // 2
    c.append(fill(mid-1, 1, z2, mid+1, 2, z2, "minecraft:air"))
    # Symmetric front windows; clear openings get glass panes.
    for wx in (x1+3, x2-3):
        c.append(fill(wx, 2, z2, wx, 3, z2, "minecraft:glass_pane"))
    # Gable-like stepped roof: courses narrow across X, with a one-block
    # eave along Z. This keeps the roof inside its own plot and off neighbours.
    width = (x2-x1)//2
    for layer in range(width + 1):
        rx1, rx2 = x1-1+layer, x2+1-layer
        rz1, rz2 = z1-1, z2+1
        c.append(fill(rx1, height+layer, rz1, rx2, height+layer, rz2, roof))
    c.append(fill((x1+x2)//2, height+width+1, z1-1,
                  (x1+x2)//2, height+width+1, z2+1, "minecraft:spruce_slab"))

def build():
    validate_layout()
    c = [
        "# THERIAN Adventurers Quarter v0.1 — local city coordinates",
        "# TEST ONLY: affects only three building footprints and their roofs.",
        "# Origin: south-west corner of the 240x240 city test plot.",
    ]
    # Guild hall: largest, enclosed public building.
    solid_building(c, 32, 34, 46, 50, "minecraft:spruce_planks",
                   "minecraft:stone_bricks", "minecraft:dark_oak_planks", 5)
    # Registry pavilion: open-sided canopy, visibly lower than the guild hall.
    c += [
        fill(50,0,34,58,0,42,"minecraft:stone_bricks"),
        fill(50,1,34,50,4,34,"minecraft:stripped_spruce_log"),
        fill(58,1,34,58,4,34,"minecraft:stripped_spruce_log"),
        fill(50,1,42,50,4,42,"minecraft:stripped_spruce_log"),
        fill(58,1,42,58,4,42,"minecraft:stripped_spruce_log"),
        fill(49,5,33,59,5,43,"minecraft:spruce_planks"),
        fill(50,6,34,58,6,42,"minecraft:spruce_slab"),
        setblock(54,1,42,"minecraft:barrel[facing=south]"),
        setblock(54,2,42,"minecraft:oak_sign[rotation=8]"),
    ]
    # Supply store: enclosed utility building with a wide loading opening.
    c += [
        fill(50,0,46,58,0,53,"minecraft:stone_bricks"),
        fill(50,1,46,58,5,53,"minecraft:spruce_planks"),
        fill(51,1,47,57,4,52,"minecraft:air"),
        fill(50,1,46,50,5,46,"minecraft:stripped_spruce_log"),
        fill(58,1,46,58,5,46,"minecraft:stripped_spruce_log"),
        fill(50,1,53,50,5,53,"minecraft:stripped_spruce_log"),
        fill(58,1,53,58,5,53,"minecraft:stripped_spruce_log"),
        fill(53,1,53,55,3,53,"minecraft:air"),
        fill(49,6,45,59,6,54,"minecraft:dark_oak_planks"),
        fill(50,7,46,58,7,53,"minecraft:dark_oak_planks"),
        fill(51,8,47,57,8,52,"minecraft:dark_oak_planks"),
        setblock(52,1,48,"minecraft:barrel[facing=east]"),
        setblock(56,1,48,"minecraft:barrel[facing=west]"),
    ]
    return "\n".join(c) + "\n"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="build/therian_adventurers_quarter_v01.mcfunction")
    args = parser.parse_args()
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    content = build()
    target.write_text(content, encoding="utf-8")
    print(f"Wrote {target}: {len(content.splitlines())} commands")
    print("Layout check: PASS (all footprints inside quarter; no overlaps)")
    print("WARNING: run only in a disposable flat test world.")

if __name__ == "__main__":
    main()
