#!/usr/bin/env python3
"""Generate original THERIAN starter buildings as Sponge v2 .schem files.

No third-party dependencies. The generated assets use vanilla Java block states only.
"""
from __future__ import annotations

import argparse
import gzip
import json
import struct
from dataclasses import dataclass
from pathlib import Path

AIR = "minecraft:air"


def put_varint(value: int) -> bytes:
    out = bytearray()
    while value & ~0x7F:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


class NBT:
    TAG_END, TAG_BYTE, TAG_SHORT, TAG_INT, TAG_LONG = 0, 1, 2, 3, 4
    TAG_BYTE_ARRAY, TAG_STRING, TAG_LIST, TAG_COMPOUND, TAG_INT_ARRAY = 7, 8, 9, 10, 11

    @staticmethod
    def name(value: str) -> bytes:
        raw = value.encode("utf-8")
        return struct.pack(">H", len(raw)) + raw

    @classmethod
    def tag(cls, kind: int, name: str, payload: bytes) -> bytes:
        return bytes([kind]) + cls.name(name) + payload

    @classmethod
    def string_payload(cls, value: str) -> bytes:
        return cls.name(value)

    @classmethod
    def compound(cls, entries: list[bytes]) -> bytes:
        return b"".join(entries) + bytes([cls.TAG_END])

    @classmethod
    def list_payload(cls, kind: int, values: list[bytes]) -> bytes:
        return bytes([kind]) + struct.pack(">i", len(values)) + b"".join(values)


@dataclass
class Build:
    name: str
    width: int
    length: int
    height: int
    blocks: dict[tuple[int, int, int], str]

    def set(self, x: int, y: int, z: int, block: str) -> None:
        if 0 <= x < self.width and 0 <= z < self.length and 0 <= y < self.height:
            self.blocks[(x, y, z)] = block

    def fill(self, x1: int, y1: int, z1: int, x2: int, y2: int, z2: int, block: str) -> None:
        for y in range(y1, y2 + 1):
            for z in range(z1, z2 + 1):
                for x in range(x1, x2 + 1):
                    self.set(x, y, z, block)


def make_build(name: str, kind: str, width: int, length: int, wall: str, roof: str) -> Build:
    height = 13 if kind in ("keep", "tower") else 10
    b = Build(name, width, length, height, {})
    cx, cz = width // 2, length // 2
    # Foundation and floor.
    b.fill(0, 0, 0, width - 1, 0, length - 1, "minecraft:cobblestone")
    b.fill(1, 1, 1, width - 2, 1, length - 2, "minecraft:spruce_planks")
    # Perimeter walls, leaving a centered entrance on the front side.
    door_x = cx
    for y in range(2, height - (3 if kind == "keep" else 2)):
        for x in range(1, width - 1):
            if not (z := 1) == -1:
                if not (x == door_x and z == 1 and y in (2, 3)):
                    b.set(x, y, 1, wall)
            b.set(x, y, length - 2, wall)
        for z in range(2, length - 2):
            b.set(1, y, z, wall)
            b.set(width - 2, y, z, wall)
    # Door and framed windows.
    b.set(door_x, 2, 1, "minecraft:spruce_door[facing=south,half=lower,hinge=left,open=false,powered=false]")
    b.set(door_x, 3, 1, "minecraft:spruce_door[facing=south,half=upper,hinge=left,open=false,powered=false]")
    for x in (2, width - 3):
        for y in (3, 4):
            b.set(x, y, 1, "minecraft:glass_pane")
            b.set(x, y, length - 2, "minecraft:glass_pane")
    for z in (2, length - 3):
        for y in (3, 4):
            b.set(1, y, z, "minecraft:glass_pane")
            b.set(width - 2, y, z, "minecraft:glass_pane")
    # Timber frame.
    for x in (1, width - 2):
        for z in (1, length - 2):
            b.fill(x, 2, z, x, height - 3, z, "minecraft:dark_oak_log[axis=y]")
    for x in range(1, width - 1):
        b.set(x, 2, 1, "minecraft:dark_oak_log[axis=x]")
        b.set(x, 2, length - 2, "minecraft:dark_oak_log[axis=x]")
    # Interior details, deliberately sparse and walkable.
    b.set(2, 2, 2, "minecraft:lantern[hanging=false]")
    b.set(width - 3, 2, length - 3, "minecraft:barrel[facing=up,open=false]")
    if kind in ("house", "tavern"):
        b.fill(2, 2, length - 3, 2, 2, length - 4, "minecraft:bookshelf")
        b.set(width - 3, 2, 2, "minecraft:crafting_table")
        if kind == "tavern":
            b.set(cx, 2, length - 3, "minecraft:oak_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]")
            b.set(cx + 1, 2, length - 3, "minecraft:oak_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]")
    if kind == "smithy":
        b.set(2, 2, length - 3, "minecraft:blast_furnace[facing=east]")
        b.set(3, 2, length - 3, "minecraft:anvil")
        b.set(width - 3, 2, length - 3, "minecraft:smithing_table")
        b.set(width - 4, 2, length - 3, "minecraft:lava_cauldron[level=1]")
    if kind in ("keep", "tower"):
        # Upper levels and crenellated roofline.
        for y in (5, 8):
            b.fill(2, y, 2, width - 3, y, length - 3, "minecraft:spruce_planks")
        for y in range(2, height - 2):
            b.set(cx, y, cz, "minecraft:ladder[facing=south,waterlogged=false]")
        for x in range(width):
            for z in range(length):
                if x in (0, width - 1) or z in (0, length - 1):
                    b.set(x, height - 2, z, "minecraft:stone_brick_wall")
    # Roof: two slopes meet along the long ridge.
    roof_start = height - (3 if kind in ("keep", "tower") else 2)
    half = max(2, width // 2)
    for layer in range(half + 1):
        y = roof_start + layer
        if y >= height:
            break
        for x in range(layer, width - layer):
            for z in range(length):
                b.set(x, y, z, roof)
    # Eaves and chimney.
    b.fill(0, roof_start, 0, width - 1, roof_start, length - 1, roof)
    if kind in ("house", "tavern", "smithy"):
        b.fill(width - 3, roof_start + 1, length - 3, width - 2, min(height - 1, roof_start + 3), length - 2, "minecraft:bricks")
    return b


def encode_schem(build: Build) -> bytes:
    palette_names = sorted({AIR, *build.blocks.values()})
    palette = {name: i for i, name in enumerate(palette_names)}
    block_data = bytearray()
    # Sponge schematic block ordering: x changes fastest, then z, then y.
    for y in range(build.height):
        for z in range(build.length):
            for x in range(build.width):
                block_data.extend(put_varint(palette[build.blocks.get((x, y, z), AIR)]))
    palette_entries = [
        NBT.tag(NBT.TAG_INT, block, struct.pack(">i", index))
        for block, index in palette.items()
    ]
    metadata = NBT.compound([
        NBT.tag(NBT.TAG_STRING, "Name", NBT.string_payload(build.name)),
        NBT.tag(NBT.TAG_STRING, "Generator", NBT.string_payload("THERIAN original starter structures")),
    ])
    root = NBT.compound([
        NBT.tag(NBT.TAG_INT, "Version", struct.pack(">i", 2)),
        NBT.tag(NBT.TAG_SHORT, "Width", struct.pack(">h", build.width)),
        NBT.tag(NBT.TAG_SHORT, "Height", struct.pack(">h", build.height)),
        NBT.tag(NBT.TAG_SHORT, "Length", struct.pack(">h", build.length)),
        NBT.tag(NBT.TAG_INT_ARRAY, "Offset", struct.pack(">i", 3) + struct.pack(">iii", 0, 0, 0)),
        NBT.tag(NBT.TAG_COMPOUND, "Metadata", metadata),
        NBT.tag(NBT.TAG_COMPOUND, "Palette", NBT.compound(palette_entries)),
        NBT.tag(NBT.TAG_INT, "PaletteMax", struct.pack(">i", len(palette))),
        NBT.tag(NBT.TAG_BYTE_ARRAY, "BlockData", struct.pack(">i", len(block_data)) + bytes(block_data)),
        NBT.tag(NBT.TAG_LIST, "BlockEntities", NBT.list_payload(NBT.TAG_COMPOUND, [])),
        NBT.tag(NBT.TAG_LIST, "Entities", NBT.list_payload(NBT.TAG_COMPOUND, [])),
    ])
    named_root = bytes([NBT.TAG_COMPOUND]) + NBT.name("Schematic") + root
    return gzip.compress(named_root, mtime=0)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("world-generation/structures/schematics"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    specs = [
        ("house_rural_small_a", "house", 9, 11, "minecraft:oak_planks", "minecraft:spruce_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]"),
        ("tavern_village_a", "tavern", 13, 15, "minecraft:oak_planks", "minecraft:dark_oak_planks"),
        ("blacksmith_town_a", "smithy", 11, 13, "minecraft:stone_bricks", "minecraft:deepslate_tiles"),
        ("watchtower_border_a", "tower", 7, 7, "minecraft:stone_bricks", "minecraft:stone_bricks"),
        ("castle_regional_keep_a", "keep", 17, 19, "minecraft:stone_bricks", "minecraft:deepslate_bricks"),
    ]
    manifest = []
    for name, kind, width, length, wall, roof in specs:
        build = make_build(name, kind, width, length, wall, roof)
        payload = encode_schem(build)
        target = args.output / f"{name}.schem"
        target.write_bytes(payload)
        manifest.append({
            "id": name,
            "file": target.name,
            "format": "sponge_schematic_v2",
            "dimensions": [width, build.height, length],
            "block_count_non_air": len(build.blocks),
            "compressed_bytes": len(payload),
            "status": "generated_original_prototype",
            "requires_review": ["interior", "block_states", "orientation", "terrain_fit", "paper_1_21_11_runtime"]
        })
    (args.output / "manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "generator": "tools/worldgen/structures/build_library.py",
        "minecraft_target": "Java 1.21.11",
        "assets": manifest
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {len(manifest)} original structures in {args.output}")


if __name__ == "__main__":
    main()
