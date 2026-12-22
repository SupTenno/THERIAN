from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ci"))

from validate_spatial_annotations import (
    rasterize_polygon_ring,
    validate_kingdom_centre_locations,
)
from build_spatial_annotations import (
    astar_land,
    kingdom_centre_candidate,
    polygon_centroid,
    rasterize_polygon,
    sample_line,
)


class SpatialAnnotationTests(unittest.TestCase):
    def test_astar_returns_adjacent_land_path_with_matching_endpoints(self):
        land = np.ones((12, 12), dtype=bool)
        land[5, 2:10] = False
        land[5, 6] = True
        slope = np.zeros(land.shape, dtype=np.float32)

        path = astar_land((1, 1), (10, 10), land, slope)

        self.assertTrue(path)
        self.assertEqual(path[0], [1, 1])
        self.assertEqual(path[-1], [10, 10])
        for (x1, z1), (x2, z2) in zip(path, path[1:]):
            self.assertLessEqual(max(abs(x2 - x1), abs(z2 - z1)), 1)
            self.assertNotEqual((x1, z1), (x2, z2))
            self.assertTrue(land[z2, x2])

    def test_astar_rejects_out_of_bounds_endpoints(self):
        land = np.ones((8, 8), dtype=bool)
        slope = np.zeros(land.shape, dtype=np.float32)

        self.assertEqual(astar_land((-1, 2), (6, 6), land, slope), [])
        self.assertEqual(astar_land((2, 2), (8, 6), land, slope), [])

    def test_astar_rejects_water_endpoints(self):
        land = np.ones((8, 8), dtype=bool)
        land[2, 2] = False
        slope = np.zeros(land.shape, dtype=np.float32)

        self.assertEqual(astar_land((2, 2), (6, 6), land, slope), [])
        self.assertEqual(astar_land((1, 1), (2, 2), land, slope), [])

    def test_astar_does_not_cut_diagonal_corner(self):
        land = np.zeros((4, 4), dtype=bool)
        land[1, 1] = True
        land[2, 2] = True
        slope = np.zeros(land.shape, dtype=np.float32)

        self.assertEqual(astar_land((1, 1), (2, 2), land, slope), [])

    def test_astar_prefers_flatter_route_when_detour_is_available(self):
        land = np.ones((9, 12), dtype=bool)
        slope = np.zeros(land.shape, dtype=np.float32)
        slope[4, 2:10] = 0.8

        path = astar_land((1, 4), (10, 4), land, slope)

        self.assertTrue(path)
        self.assertTrue(any(z != 4 for _, z in path[1:-1]))

    def test_sample_line_includes_endpoints_and_respects_step(self):
        points = sample_line([[0, 0], [20, 0]], step=8.0)

        self.assertEqual(points[0], (0, 0))
        self.assertEqual(points[-1], (20, 0))
        self.assertTrue(all(
            np.hypot(x2 - x1, z2 - z1) <= 8.0
            for (x1, z1), (x2, z2) in zip(points, points[1:])
        ))

    def test_kingdom_centre_candidate_stays_inside_source_polygon(self):
        ring = [[2, 2], [6, 2], [6, 6], [2, 6], [2, 2]]
        score = np.zeros((10, 10), dtype=np.float32)
        score[8, 8] = 9.0  # Better score, but outside the kingdom.
        score[3, 3] = 4.0

        candidate = kingdom_centre_candidate(
            {"type": "Polygon", "coordinates": [ring]},
            score,
        )

        self.assertEqual(candidate, (3, 3, 4.0))
        self.assertTrue(rasterize_polygon(ring, 10)[candidate[1], candidate[0]])

    def test_kingdom_centre_falls_back_to_polygon_when_local_window_is_empty(self):
        ring = [[2, 2], [8, 2], [8, 8], [2, 8], [2, 2]]
        score = np.zeros((12, 12), dtype=np.float32)
        score[2, 2] = 3.0

        candidate = kingdom_centre_candidate(
            {"type": "Polygon", "coordinates": [ring]},
            score,
            radius=1,
        )

        self.assertEqual(candidate, (2, 2, 3.0))

    def test_kingdom_centre_returns_none_without_habitable_land(self):
        ring = [[2, 2], [6, 2], [6, 6], [2, 6], [2, 2]]
        score = np.zeros((10, 10), dtype=np.float32)

        self.assertIsNone(kingdom_centre_candidate(
            {"type": "Polygon", "coordinates": [ring]},
            score,
        ))

    def test_qa_accepts_kingdom_centre_inside_source_polygon(self):
        ring = [[2, 2], [6, 2], [6, 6], [2, 6], [2, 2]]
        masks = {"KINGDOM-01": rasterize_polygon_ring(ring, 10)}
        features = [{
            "properties": {
                "id": "KINGDOM-01-CENTRE-OPTION",
                "annotation": "future_kingdom_centre",
            },
            "geometry": {"type": "Point", "coordinates": [3, 3]},
        }]

        self.assertEqual(validate_kingdom_centre_locations(features, masks), [])

    def test_qa_rejects_kingdom_centre_outside_source_polygon(self):
        ring = [[2, 2], [6, 2], [6, 6], [2, 6], [2, 2]]
        masks = {"KINGDOM-01": rasterize_polygon_ring(ring, 10)}
        features = [{
            "properties": {
                "id": "KINGDOM-01-CENTRE-OPTION",
                "annotation": "future_kingdom_centre",
            },
            "geometry": {"type": "Point", "coordinates": [8, 8]},
        }]

        errors = validate_kingdom_centre_locations(features, masks)

        self.assertEqual(len(errors), 1)
        self.assertIn("outside its source kingdom polygon", errors[0])

    def test_polygon_centroid_for_rectangle(self):
        ring = [[0, 0], [8, 0], [8, 6], [0, 6], [0, 0]]

        self.assertEqual(polygon_centroid(ring), [4.0, 3.0])

    def test_polygon_centroid_falls_back_for_degenerate_ring(self):
        ring = [[2, 2], [4, 4], [6, 6], [2, 2]]

        centroid = polygon_centroid(ring)

        self.assertEqual(centroid, [4.0, 4.0])


if __name__ == "__main__":
    unittest.main()
