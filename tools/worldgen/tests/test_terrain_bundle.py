from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from export_terrain_bundle import (
    CELL, FLAG_LAND, FLAG_LAKE, FLAG_RIVER, FLAG_TREE, FLAG_WATER,
    HEADER, build_cells, choose_spawn, export_bundle, validate_bundle_header,
)


def sample_layers(size=32):
    y, x = np.indices((size, size))
    land = np.ones((size, size), dtype=bool)
    land[0, :] = False
    land[-1, :] = False
    land[:, 0] = False
    land[:, -1] = False
    height = (18.0 + x * 0.15 + y * 0.1).astype(np.float32)
    filled = height.copy()
    centerline = np.zeros_like(land)
    centerline[16, 4:28] = True
    river = np.zeros_like(land)
    river[15:18, 4:28] = True
    lake = np.zeros_like(land)
    lake[8:11, 8:11] = True
    filled[lake] += 3.5
    accumulation = np.zeros((size, size), dtype=np.uint32)
    accumulation[centerline] = 5000
    tree = np.zeros_like(land)
    tree[20, 20] = True
    biome = np.ones((size, size), dtype=np.uint8)
    species = np.zeros((size, size), dtype=np.uint8)
    species[tree] = 1
    return {
        "land": land, "height": height, "filled_height": filled,
        "river_mask": river, "lake_mask": lake, "river_centerline": centerline,
        "flow_accumulation": accumulation, "biome_code": biome,
        "tree_mask": tree, "tree_species": species,
    }


class TerrainBundleTests(unittest.TestCase):
    def test_binary_cell_layout_is_eight_bytes(self):
        self.assertEqual(CELL.itemsize, 8)
        self.assertEqual(HEADER.size, 44)

    def test_water_and_terrain_flags_are_consistent(self):
        cells, _ = build_cells(sample_layers())
        self.assertTrue(np.all((cells["flags"][:, 0] & FLAG_WATER) != 0))
        self.assertTrue(np.all((cells["flags"][1:-1, 1:-1] & FLAG_LAND) != 0))
        self.assertTrue(np.all((cells["flags"][15:18, 4:28] & FLAG_RIVER) != 0))
        self.assertTrue(np.all((cells["flags"][8:11, 8:11] & FLAG_LAKE) != 0))
        self.assertTrue((cells["flags"][20, 20] & FLAG_TREE) != 0)
        self.assertTrue(np.all(cells["ground"][15:18, 4:28] < cells["water"][15:18, 4:28]))

    def test_spawn_is_dry_flat_and_reproducible(self):
        layers = sample_layers()
        x1, z1, slope1, distance1 = choose_spawn(
            layers["height"], layers["land"], layers["river_mask"],
            layers["lake_mask"], layers["tree_mask"],
        )
        x2, z2, _, _ = choose_spawn(
            layers["height"], layers["land"], layers["river_mask"],
            layers["lake_mask"], layers["tree_mask"],
        )
        self.assertEqual((x1, z1), (x2, z2))
        self.assertTrue(layers["land"][z1, x1])
        self.assertFalse(layers["river_mask"][z1, x1])
        self.assertFalse(layers["lake_mask"][z1, x1])
        self.assertFalse(layers["tree_mask"][z1, x1])
        self.assertLessEqual(slope1, 0.12)
        self.assertGreaterEqual(distance1, 8.0)

    def test_export_bundle_writes_java_compatible_sha256_sidecar(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            layers_path = root / "layers.npz"
            output_path = root / "terrain.bundle"
            np.savez(layers_path, **sample_layers())

            metadata = export_bundle(layers_path, output_path)

            sidecar = output_path.with_suffix(output_path.suffix + ".sha256")
            expected_digest = hashlib.sha256(output_path.read_bytes()).hexdigest()
            self.assertEqual(metadata["sha256"], expected_digest)
            self.assertEqual(
                sidecar.read_text(encoding="ascii"),
                f"{expected_digest}  {output_path.name}\n",
            )
            self.assertLessEqual(sidecar.stat().st_size, 256)
            self.assertEqual(
                json.loads(output_path.with_suffix(".bundle.json").read_text(encoding="utf-8"))["sha256"],
                expected_digest,
            )

    def test_exporter_rejects_vertical_range_above_java_loader_limit(self):
        with self.assertRaisesRegex(ValueError, "span at most 1024"):
            build_cells(sample_layers(), sea_level=63, min_y=-512, max_y=513)

    def test_exporter_rejects_invalid_vertical_order(self):
        with self.assertRaisesRegex(ValueError, "min_y < sea_level < max_y"):
            build_cells(sample_layers(), sea_level=63, min_y=64, max_y=320)

    def test_exporter_rejects_raster_larger_than_java_loader_limit(self):
        with self.assertRaisesRegex(ValueError, "Java loader limits"):
            validate_bundle_header(4001, 4000, 63, -64, 320, 0, 0)

    def test_exporter_rejects_world_origin_coordinate_overflow(self):
        with self.assertRaisesRegex(ValueError, "X coordinates exceed"):
            validate_bundle_header(32, 32, 63, -64, 320, 2**31 - 16, 0)

    def test_exporter_rejects_header_values_outside_signed_int32(self):
        with self.assertRaisesRegex(ValueError, "signed 32-bit integer"):
            validate_bundle_header(32, 32, 63, -64, 320, 2**31, 0)

    def test_rejects_non_binary_natural_layer_masks(self):
        layers = sample_layers()
        layers["tree_mask"] = layers["tree_mask"].astype(np.uint8)
        layers["tree_mask"][20, 20] = 2
        with self.assertRaisesRegex(ValueError, "tree_mask mask must contain only 0 or 1"):
            build_cells(layers)

    def test_rejects_biome_code_before_uint8_narrowing(self):
        layers = sample_layers()
        layers["biome_code"] = layers["biome_code"].astype(np.uint16)
        layers["biome_code"][5, 5] = 256
        with self.assertRaisesRegex(ValueError, "Unknown biome code"):
            build_cells(layers)

    def test_rejects_tree_species_before_uint8_narrowing(self):
        layers = sample_layers()
        layers["tree_species"] = layers["tree_species"].astype(np.uint16)
        layers["tree_species"][20, 20] = 256
        with self.assertRaisesRegex(ValueError, "Unknown tree species"):
            build_cells(layers)

    def test_rejects_tree_species_without_tree_candidate(self):
        layers = sample_layers()
        layers["tree_mask"][20, 20] = False
        with self.assertRaisesRegex(ValueError, "exactly for tree candidates"):
            build_cells(layers)

    def test_rejects_tree_candidate_without_tree_species(self):
        layers = sample_layers()
        layers["tree_species"][20, 20] = 0
        with self.assertRaisesRegex(ValueError, "exactly for tree candidates"):
            build_cells(layers)

    def test_rejects_negative_flow_accumulation_before_uint32_narrowing(self):
        layers = sample_layers()
        layers["flow_accumulation"] = layers["flow_accumulation"].astype(np.int64)
        layers["flow_accumulation"][16, 4] = -1
        with self.assertRaisesRegex(ValueError, "Flow accumulation cannot be represented"):
            build_cells(layers)

    def test_rejects_flow_accumulation_above_uint32_before_narrowing(self):
        layers = sample_layers()
        layers["flow_accumulation"] = layers["flow_accumulation"].astype(np.uint64)
        layers["flow_accumulation"][16, 4] = np.iinfo(np.uint32).max + 1
        with self.assertRaisesRegex(ValueError, "Flow accumulation cannot be represented"):
            build_cells(layers)

    def test_export_bundle_rejects_water_outside_land_masks(self):
        layers = sample_layers()
        layers["river_mask"][0, 3] = True
        with self.assertRaisesRegex(ValueError, "contained by land"):
            build_cells(layers)


if __name__ == "__main__":
    unittest.main()
