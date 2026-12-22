import tempfile
import unittest
from pathlib import Path

import numpy as np

from tools.worldgen.settlements.terrain_bundle_adapter import (
    describe_terrain_source, load_canonical_terrain_cells,
)
from tools.worldgen.settlements.site_evaluator import FloodStatus


class TerrainBundleAdapterTests(unittest.TestCase):
    def make_layers(self, path: Path):
        shape = (16, 16)
        land = np.ones(shape, dtype=bool)
        land[[0, -1], :] = False
        land[:, [0, -1]] = False
        river = np.zeros(shape, dtype=bool)
        lake = np.zeros(shape, dtype=bool)
        trees = np.zeros(shape, dtype=bool)
        tree_species = np.zeros(shape, dtype=np.uint8)
        centerline = np.zeros(shape, dtype=bool)
        accumulation = np.zeros(shape, dtype=np.uint32)
        centerline[8, 8] = True
        accumulation[8, 8] = 10
        river[8, 8] = True
        np.savez_compressed(
            path,
            height=np.full(shape, 10.0, dtype=np.float32),
            land=land,
            filled_height=np.full(shape, 10.0, dtype=np.float32),
            river_mask=river,
            lake_mask=lake,
            biome_code=np.ones(shape, dtype=np.uint8),
            tree_mask=trees,
            tree_species=tree_species,
            river_centerline=centerline,
            flow_accumulation=accumulation,
        )

    def test_maps_existing_bundle_semantics_and_world_origin(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "layers.npz"
            self.make_layers(path)
            cells = load_canonical_terrain_cells(
                path, origin_x=1200, origin_z=-400,
                bounds=(1204, -396, 1212, -388), sea_level=63
            )
        self.assertEqual(len(cells), 64)
        self.assertEqual(cells[(1208, -392)].height, 71)
        self.assertEqual(cells[(1208, -392)].river, True)
        self.assertEqual(cells[(1208, -392)].water, True)
        self.assertFalse(cells[(1208, -392)].buildable)
        self.assertEqual(cells[(1207, -392)].flood_status, FloodStatus.UNKNOWN)
        self.assertEqual(cells[(1207, -392)].biome, "code:1")

    def test_source_fingerprint_and_coordinate_contract_are_explicit(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "layers.npz"
            self.make_layers(path)
            metadata = describe_terrain_source(
                path, origin_x=1200, origin_z=-400,
                bounds=(1204, -396, 1212, -388),
            )
        self.assertEqual(metadata["coordinate_contract_version"], 1)
        self.assertEqual(metadata["raster_coordinate_system"], "LOCAL_XZ")
        self.assertEqual(metadata["world_coordinate_system"], "MINECRAFT_BLOCK_XZ")
        self.assertEqual(metadata["origin_status"], "local_generation_origin_only")
        self.assertEqual(metadata["resolution"], [16, 16])
        self.assertEqual(len(metadata["sha256"]), 64)

    def test_rejects_bounds_outside_raster_instead_of_clipping(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "layers.npz"
            self.make_layers(path)
            with self.assertRaisesRegex(ValueError, "not fully covered"):
                load_canonical_terrain_cells(path, bounds=(-1, 0, 4, 4))

    def test_rejects_invalid_core_layer_data(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "invalid.npz"
            np.savez_compressed(path, land=np.ones((4, 4), dtype=bool))
            with self.assertRaises(ValueError):
                load_canonical_terrain_cells(path, bounds=(0, 0, 8, 8))


if __name__ == "__main__":
    unittest.main()
