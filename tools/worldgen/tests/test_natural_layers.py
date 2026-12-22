from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build_natural_layers import (
    coastal_land_mask,
    drainage_accumulation,
    priority_flood,
    trace_rivers,
)


class NaturalLayerHydrologyTests(unittest.TestCase):
    def test_coastal_land_mask_does_not_wrap_across_raster_edges(self):
        land = np.ones((5, 5), dtype=bool)
        land[0, 0] = False

        coast = coastal_land_mask(land)

        self.assertFalse(coast[0, 0])
        self.assertTrue(coast[0, 1])
        self.assertTrue(coast[1, 0])
        self.assertFalse(coast[4, 4])

    def test_priority_flood_routes_every_land_cell_to_a_coastal_outlet(self):
        land = np.zeros((7, 7), dtype=bool)
        land[1:6, 1:6] = True
        elevation = np.zeros(land.shape, dtype=np.float32)
        elevation[3, 3] = -12.0

        filled, parent, order = priority_flood(elevation, land)

        self.assertEqual(order.size, int(land.sum()))
        self.assertEqual(np.unique(order).size, order.size)
        rank = np.full(land.shape, -1, dtype=np.int32)
        rank.flat[order] = np.arange(order.size, dtype=np.int32)
        for z, x in zip(*np.nonzero(land)):
            p = int(parent[z, x])
            if p >= 0:
                pz, px = divmod(p, land.shape[1])
                self.assertTrue(land[pz, px])
                self.assertLess(rank[pz, px], rank[z, x])
                self.assertLessEqual(filled[pz, px], filled[z, x])
            else:
                self.assertTrue(coastal_land_mask(land)[z, x])
        self.assertGreater(filled[3, 3], elevation[3, 3])

    def test_drainage_accumulation_conserves_land_cells_at_outlets(self):
        land = np.zeros((9, 9), dtype=bool)
        land[1:8, 1:8] = True
        elevation = np.zeros(land.shape, dtype=np.float32)
        elevation[4, 4] = -8.0
        _, parent, order = priority_flood(elevation, land)

        accumulation = drainage_accumulation(parent, order, land)
        outlets = land & (parent < 0)

        self.assertTrue(np.all(accumulation[land] >= 1))
        self.assertTrue(np.all(accumulation[~land] == 0))
        self.assertEqual(int(accumulation[outlets].sum()), int(land.sum()))
        for z, x in zip(*np.nonzero(land & (parent >= 0))):
            pz, px = divmod(int(parent[z, x]), land.shape[1])
            self.assertGreaterEqual(accumulation[pz, px], accumulation[z, x])

    def test_traced_river_segments_terminate_at_coastal_outlets(self):
        land = np.zeros((24, 24), dtype=bool)
        land[1:23, 1:23] = True
        elevation = np.zeros(land.shape, dtype=np.float32)
        elevation[12, 12] = -5.0
        _, parent, order = priority_flood(elevation, land)
        accumulation = drainage_accumulation(parent, order, land)

        stream, features = trace_rivers(
            accumulation,
            parent,
            land,
            threshold=1,
            major_threshold=int(land.sum()) + 1,
        )

        coast = coastal_land_mask(land)
        self.assertTrue(np.any(stream))
        self.assertTrue(features)
        for feature in features:
            coordinates = feature["geometry"]["coordinates"]
            self.assertGreaterEqual(len(coordinates), 8)
            x, z = coordinates[-1]
            self.assertTrue(coast[z, x])
            self.assertEqual(parent[z, x], -1)
            self.assertTrue(all(land[point[1], point[0]] for point in coordinates))

    def test_river_threshold_above_catchment_produces_no_streams(self):
        land = np.ones((5, 5), dtype=bool)
        parent = np.full(land.shape, -1, dtype=np.int32)
        accumulation = np.ones(land.shape, dtype=np.uint32)

        stream, features = trace_rivers(
            accumulation,
            parent,
            land,
            threshold=2,
            major_threshold=10,
        )

        self.assertFalse(np.any(stream))
        self.assertEqual(features, [])


if __name__ == "__main__":
    unittest.main()
