from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build_natural_layers import coastal_land_mask, priority_flood
from build_spatial_annotations import astar_land


class HydrologyTests(unittest.TestCase):
    def test_coastal_mask_does_not_wrap_at_raster_edges(self) -> None:
        land = np.zeros((5, 5), dtype=bool)
        land[2, 0] = True
        land[2, 4] = True
        coast = coastal_land_mask(land)
        self.assertFalse(coast[2, 0])
        self.assertFalse(coast[2, 4])

    def test_priority_flood_visits_land_and_parents_precede_children(self) -> None:
        land = np.zeros((9, 9), dtype=bool)
        land[2:7, 2:7] = True
        elevation = np.full((9, 9), 10.0, dtype=np.float32)
        elevation[4, 4] = -5.0

        filled, parent, order = priority_flood(elevation, land)
        rank = np.full(land.shape, -1, dtype=np.int32)
        rank.flat[order] = np.arange(order.size, dtype=np.int32)
        children = np.flatnonzero(land & (parent >= 0))

        self.assertEqual(order.size, int(land.sum()))
        self.assertTrue(np.all(rank.flat[parent.flat[children]] < rank.flat[children]))
        self.assertTrue(np.all(filled[land] >= elevation[land]))


class PathfindingTests(unittest.TestCase):
    def test_astar_rejects_diagonal_corner_cutting(self) -> None:
        land = np.array([[True, False], [False, True]], dtype=bool)
        path = astar_land((0, 0), (1, 1), land, np.zeros((2, 2), dtype=np.float32))
        self.assertEqual(path, [])

    def test_astar_allows_clear_diagonal(self) -> None:
        land = np.ones((2, 2), dtype=bool)
        path = astar_land((0, 0), (1, 1), land, np.zeros((2, 2), dtype=np.float32))
        self.assertEqual(path, [[0, 0], [1, 1]])

    def test_astar_never_leaves_land(self) -> None:
        land = np.ones((7, 7), dtype=bool)
        land[2:5, 3] = False
        land[3, 3] = True
        slope = np.zeros((7, 7), dtype=np.float32)
        path = astar_land((0, 0), (6, 6), land, slope)
        self.assertTrue(path)
        for x, z in path:
            self.assertTrue(land[z, x])


if __name__ == "__main__":
    unittest.main()
