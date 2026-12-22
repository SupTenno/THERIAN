from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build_spatial_annotations import load_spatial_inputs


class SpatialAnnotationInputTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.heightmap = self.root / "heightmap.png"
        self.layers = self.root / "layers.npz"
        Image.fromarray(np.zeros((1200, 1200), dtype=np.uint16)).save(self.heightmap)
        self.land = np.ones((1200, 1200), dtype=bool)
        self.river = np.zeros((1200, 1200), dtype=bool)
        self.lake = np.zeros((1200, 1200), dtype=bool)
        self.region_id = np.zeros((1200, 1200), dtype=np.uint8)

    def write_layers(self, **overrides: np.ndarray) -> None:
        arrays = {
            "land": self.land,
            "river_mask": self.river,
            "lake_mask": self.lake,
            "region_id": self.region_id,
        }
        arrays.update(overrides)
        np.savez_compressed(self.layers, **arrays)

    def test_loads_valid_inputs_and_decodes_heightmap(self) -> None:
        self.write_layers()

        height, land, river, lake, region_id = load_spatial_inputs(
            self.heightmap, self.layers
        )

        self.assertEqual(height.shape, (1200, 1200))
        self.assertAlmostEqual(float(height[0, 0]), -100.0)
        self.assertTrue(land.all())
        self.assertFalse(river.any())
        self.assertFalse(lake.any())
        self.assertTrue(np.issubdtype(region_id.dtype, np.integer))

    def test_rejects_heightmap_with_wrong_dimensions(self) -> None:
        Image.fromarray(np.zeros((16, 16), dtype=np.uint16)).save(self.heightmap)
        self.write_layers()

        with self.assertRaisesRegex(ValueError, "1200x1200 uint16 PNG"):
            load_spatial_inputs(self.heightmap, self.layers)

    def test_rejects_missing_required_layer(self) -> None:
        np.savez_compressed(
            self.layers,
            land=self.land,
            river_mask=self.river,
            lake_mask=self.lake,
        )

        with self.assertRaisesRegex(ValueError, "missing arrays: region_id"):
            load_spatial_inputs(self.heightmap, self.layers)

    def test_rejects_layer_with_wrong_dimensions(self) -> None:
        self.write_layers(region_id=np.zeros((16, 16), dtype=np.uint8))

        with self.assertRaisesRegex(ValueError, "region_id must be 1200x1200"):
            load_spatial_inputs(self.heightmap, self.layers)

    def test_rejects_non_boolean_masks(self) -> None:
        self.write_layers(river_mask=np.zeros((1200, 1200), dtype=np.uint8))

        with self.assertRaisesRegex(ValueError, "river_mask must contain boolean"):
            load_spatial_inputs(self.heightmap, self.layers)

    def test_rejects_empty_land_mask(self) -> None:
        self.write_layers(land=np.zeros((1200, 1200), dtype=bool))

        with self.assertRaisesRegex(ValueError, "land mask contains no land"):
            load_spatial_inputs(self.heightmap, self.layers)

    def test_rejects_water_masks_outside_land(self) -> None:
        land = self.land.copy()
        land[0, 0] = False
        river = self.river.copy()
        river[0, 0] = True
        self.write_layers(land=land, river_mask=river)

        with self.assertRaisesRegex(ValueError, "contained within land"):
            load_spatial_inputs(self.heightmap, self.layers)

    def test_rejects_overlapping_river_and_lake_masks(self) -> None:
        river = self.river.copy()
        lake = self.lake.copy()
        river[0, 0] = True
        lake[0, 0] = True
        self.write_layers(river_mask=river, lake_mask=lake)

        with self.assertRaisesRegex(ValueError, "must not overlap"):
            load_spatial_inputs(self.heightmap, self.layers)

    def test_rejects_unknown_region_id_on_land(self) -> None:
        region_id = self.region_id.copy()
        region_id[0, 0] = 5
        self.write_layers(region_id=region_id)

        with self.assertRaisesRegex(ValueError, "range 0..4"):
            load_spatial_inputs(self.heightmap, self.layers)


if __name__ == "__main__":
    unittest.main()
