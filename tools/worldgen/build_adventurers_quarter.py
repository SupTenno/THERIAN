#!/usr/bin/env python3
"""Generate the first THERIAN quarter inside the northern expedition zone."""
from pathlib import Path
import argparse

QUARTER = (78, 28, 108, 55)
BUILDINGS = [
    ("guild", 80, 30, 92, 44),
    ("registry", 96, 30, 102, 36),
    ("supply", 96, 40, 102, 46),
]

def fill(x1,y1,z1,x2,y2,z2,block):
    return f"fill ~{x1} ~{y1} ~{z1} ~{x2} ~{y2} ~{z2} {block}"

def setblock(x,y,z,block):
    return f"setblock ~{x} ~{y} ~{z} {block}"

def overlaps(a,b):
    return not (a[3] < b[1] or b[3] < a[1] or a[4] < b[2] or b[4] < a[2])

def validate_layout():
    qx1,qz1,qx2,qz2 = QUARTER
    for name,x1,z1,x2,z2 in BUILDINGS:
        if x1 < qx1 or z1 < qz1 or x2 > qx2 or z2 > qz2:
            raise ValueError(f"{name} outside northern expedition zone")
    for i,a in enumerate(BUILDINGS):
        for b in BUILDINGS[i+1:]:
            if overlaps(a,b):
                raise ValueError(f"overlap: {a[0]} / {b[0]}")

def guild(c):
    x1,z1,x2,z2 = 80,30,92,44
    c.extend([
        fill(x1,0,z1,x2,0,z2,"minecraft:stone_bricks"),
        fill(x1,1,z1,x2,5,z2,"minecraft:spruce_planks"),
        fill(x1+1,1,z1+1,x2-1,4,z2-1,"minecraft:air"),
    ])
    for x in (x1,x2):
        for z in (z1,z2):
            c.append(fill(x,1,z,x,5,z,"minecraft:stripped_spruce_log"))
    c.append(fill(86,1,44,87,2,44,"minecraft:air"))
    c.append(setblock(86,1,44,"minecraft:spruce_door[facing=south,half=lower,hinge=left,open=false,powered=false]"))
    c.append(setblock(86,2,44,"minecraft:spruce_door[facing=south,half=upper,hinge=left,open=false,powered=false]"))
    c.append(setblock(87,1,44,"minecraft:spruce_door[facing=south,half=lower,hinge=right,open=false,powered=false]"))
    c.append(setblock(87,2,44,"minecraft:spruce_door[facing=south,half=upper,hinge=right,open=false,powered=false]"))
    # Two front windows; no block-state-dependent pane placement.
    c.append(fill(82,2,44,82,3,44,"minecraft:glass_pane"))
    c.append(fill(90,2,44,90,3,44,"minecraft:glass_pane"))
    # Gabled stepped roof: narrow ridge along the long axis.
    for layer in range(7):
        c.append(fill(79+layer,5+layer,29,93-layer,5+layer,45,"minecraft:dark_oak_planks"))
    c.append(fill(86,12,29,86,12,45,"minecraft:spruce_slab"))
    # Interior service counter and contract board.
    c.append(fill(82,1,33,83,1,33,"minecraft:barrel"))
    c.append(fill(89,2,31,90,3,31,"minecraft:oak_planks"))

def pavilion(c):
    c.extend([
        fill(96,0,30,102,0,36,"minecraft:stone_bricks"),
        fill(96,1,30,96,4,30,"minecraft:stripped_spruce_log"),
        fill(102,1,30,102,4,30,"minecraft:stripped_spruce_log"),
        fill(96,1,36,96,4,36,"minecraft:stripped_spruce_log"),
        fill(102,1,36,102,4,36,"minecraft:stripped_spruce_log"),
        fill(95,5,29,103,5,37,"minecraft:spruce_planks"),
        fill(96,6,30,102,6,36,"minecraft:spruce_slab"),
        setblock(98,1,35,"minecraft:barrel"),
        setblock(99,1,36,"minecraft:oak_sign[rotation=8]"),
    ])

def warehouse(c):
    c.extend([
        fill(96,0,40,102,0,46,"minecraft:stone_bricks"),
        fill(96,1,40,102,5,46,"minecraft:spruce_planks"),
        fill(97,1,41,101,4,45,"minecraft:air"),
        fill(96,1,40,96,5,40,"minecraft:stripped_spruce_log"),
        fill(102,1,40,102,5,40,"minecraft:stripped_spruce_log"),
        fill(96,1,46,96,5,46,"minecraft:stripped_spruce_log"),
        fill(102,1,46,102,5,46,"minecraft:stripped_spruce_log"),
        fill(98,1,46,100,3,46,"minecraft:air"),
        fill(95,6,39,103,6,47,"minecraft:dark_oak_planks"),
        fill(96,7,40,102,7,46,"minecraft:dark_oak_planks"),
        fill(97,8,41,101,8,45,"minecraft:dark_oak_planks"),
        setblock(97,1,42,"minecraft:barrel"),
        setblock(101,1,42,"minecraft:barrel"),
    ])

def build():
    validate_layout()
    commands = [
        "# THERIAN northern expedition quarter v0.2",
        "# Local coordinates from the south-west city origin.",
        "# TEST ONLY: run after the city skeleton in a disposable flat world."
    ]
    guild(commands)
    pavilion(commands)
    warehouse(commands)
    return "\n".join(commands) + "\n"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="build/therian_adventurers_quarter_v02.mcfunction")
    args = parser.parse_args()
    target = Path(args.output)
    target.parent.mkdir(parents=True,exist_ok=True)
    result = build()
    target.write_text(result,encoding="utf-8")
    print(f"Wrote {target}: {len(result.splitlines())} commands")
    print("PASS: all building footprints fit the northern expedition zone")
    print("WARNING: test world only; Minecraft execution has not been verified")

if __name__ == "__main__":
    main()
