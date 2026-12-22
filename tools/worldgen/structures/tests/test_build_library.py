import gzip
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "worldgen" / "structures"))
import build_library as library


def read_name(data, offset):
    size = struct.unpack_from(">H", data, offset)[0]
    offset += 2
    return data[offset:offset + size].decode("utf-8"), offset + size


def read_payload(data, offset, kind):
    if kind == 1:
        return data[offset], offset + 1
    if kind == 2:
        return struct.unpack_from(">h", data, offset)[0], offset + 2
    if kind == 3:
        return struct.unpack_from(">i", data, offset)[0], offset + 4
    if kind == 7:
        size = struct.unpack_from(">i", data, offset)[0]
        offset += 4
        return data[offset:offset + size], offset + size
    if kind == 8:
        return read_name(data, offset)
    if kind == 9:
        child_kind = data[offset]
        count = struct.unpack_from(">i", data, offset + 1)[0]
        offset += 5
        values = []
        for _ in range(count):
            value, offset = read_payload(data, offset, child_kind)
            values.append(value)
        return values, offset
    if kind == 10:
        values = {}
        while data[offset] != 0:
            child_kind = data[offset]
            offset += 1
            name, offset = read_name(data, offset)
            value, offset = read_payload(data, offset, child_kind)
            values[name] = value
        return values, offset + 1
    if kind == 11:
        count = struct.unpack_from(">i", data, offset)[0]
        offset += 4
        values = struct.unpack_from(">" + "i" * count, data, offset)
        return values, offset + count * 4
    raise AssertionError(f"Unsupported NBT tag {kind}")


def decode_root(payload):
    raw = gzip.decompress(payload)
    assert raw[0] == 10
    name, offset = read_name(raw, 1)
    root, offset = read_payload(raw, offset, 10)
    assert offset == len(raw)
    return name, root


def decode_varints(raw):
    values = []
    value = shift = 0
    for byte in raw:
        value |= (byte & 0x7f) << shift
        if byte & 0x80:
            shift += 7
        else:
            values.append(value)
            value = shift = 0
    if shift:
        raise AssertionError("Truncated VarInt sequence")
    return values


class SchematicTests(unittest.TestCase):
    def test_original_builds_export_valid_sponge_v2(self):
        specs = [
            ("house_rural_small_a", "house", 9, 11, "minecraft:oak_planks", "minecraft:spruce_planks"),
            ("tavern_village_a", "tavern", 13, 15, "minecraft:oak_planks", "minecraft:dark_oak_planks"),
            ("blacksmith_town_a", "smithy", 11, 13, "minecraft:stone_bricks", "minecraft:deepslate_tiles"),
            ("watchtower_border_a", "tower", 7, 7, "minecraft:stone_bricks", "minecraft:stone_bricks"),
            ("castle_regional_keep_a", "keep", 17, 19, "minecraft:stone_bricks", "minecraft:deepslate_bricks"),
        ]
        self.assertEqual(len(specs), 5)
        for name, kind, width, length, wall, roof in specs:
            with self.subTest(name=name):
                build = library.make_build(name, kind, width, length, wall, roof)
                payload = library.encode_schem(build)
                root_name, root = decode_root(payload)
                self.assertEqual(root_name, "Schematic")
                self.assertEqual(root["Version"], 2)
                self.assertEqual(root["Width"], width)
                self.assertEqual(root["Length"], length)
                self.assertEqual(root["Height"], build.height)
                palette = root["Palette"]
                self.assertIn("minecraft:air", palette)
                self.assertEqual(root["PaletteMax"], len(palette))
                indices = decode_varints(root["BlockData"])
                self.assertEqual(len(indices), width * length * build.height)
                self.assertTrue(all(0 <= index < len(palette) for index in indices))
                self.assertGreater(len(set(indices)), 4)
                self.assertEqual(root["BlockEntities"], [])
                self.assertEqual(root["Entities"], [])


if __name__ == "__main__":
    unittest.main()
