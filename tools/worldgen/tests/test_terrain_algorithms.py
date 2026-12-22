from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ci"))

from build_natural_layers import coastal_land_mask, drainage_accumulation, lake_mask_invariants, priority_flood, read_heightmap, region_map, trace_rivers, validate_river_thresholds
from build_spatial_annotations import astar_land, sample_line
from validate_spatial_annotations import validate_route_completeness


class HeightmapLoadingTests(unittest.TestCase):
    def test_reads_16_bit_heightmap_and_decodes_range(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "heightmap.png"
            encoded = np.zeros((1200, 1200), dtype=np.uint16)
            encoded[0, 0] = 65535
            Image.fromarray(encoded).save(path)

            height = read_heightmap(path)

        self.assertEqual(height.shape, (1200, 1200))
        self.assertAlmostEqual(float(height[0, 0]), 150.0)
        self.assertAlmostEqual(float(height[1, 1]), -100.0)

    def test_rejects_heightmap_with_wrong_dimensions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "heightmap.png"
            Image.fromarray(np.zeros((16, 16), dtype=np.uint16)).save(path)

            with self.assertRaisesRegex(ValueError, "1200x1200 uint16 PNG"):
                read_heightmap(path)

    def test_reports_unreadable_heightmap(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.png"

            with self.assertRaisesRegex(ValueError, "Cannot read heightmap image"):
                read_heightmap(path)


class RiverThresholdTests(unittest.TestCase):
    def test_accepts_ordered_positive_thresholds(self) -> None:
        validate_river_thresholds(2600, 18000)
        validate_river_thresholds(1, 1)

    def test_rejects_zero_or_negative_river_threshold(self) -> None:
        for threshold in (0, -1):
            with self.subTest(threshold=threshold):
                with self.assertRaisesRegex(ValueError, "positive cell count"):
                    validate_river_thresholds(threshold, 18000)

    def test_rejects_major_threshold_below_river_threshold(self) -> None:
        with self.assertRaisesRegex(ValueError, "greater than or equal"):
            validate_river_thresholds(2600, 2599)


class HydrologyTests(unittest.TestCase):
    def test_coastal_mask_does_not_wrap_at_raster_edges(self) -> None:
        land = np.ones((5, 5), dtype=bool)
        land[:, 4] = False
        coast = coastal_land_mask(land)
        self.assertFalse(coast[2, 0])

    def test_drainage_accumulation_conserves_all_land_cells_at_outlets(self) -> None:
        land = np.zeros((9, 9), dtype=bool)
        land[2:7, 2:7] = True
        elevation = np.full((9, 9), 10.0, dtype=np.float32)
        elevation[4, 4] = -5.0

        _, parent, order = priority_flood(elevation, land)
        accumulation = drainage_accumulation(parent, order, land)
        outlets = land & (parent < 0)

        self.assertGreater(int(outlets.sum()), 0)
        self.assertTrue(np.all(coastal_land_mask(land)[outlets]))
        self.assertEqual(int(accumulation[outlets].sum()), int(land.sum()))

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


class LakeMaskInvariantTests(unittest.TestCase):
    def test_accepts_separate_lake_components_on_land(self) -> None:
        land = np.ones((12, 12), dtype=bool)
        river = np.zeros(land.shape, dtype=bool)
        lakes = np.zeros(land.shape, dtype=bool)
        lakes[1:6, 1:6] = True
        lakes[7:12, 7:12] = True

        self.assertTrue(lake_mask_invariants(land, river, lakes))

    def test_rejects_lake_cells_outside_land(self) -> None:
        land = np.ones((8, 8), dtype=bool)
        land[3, 3] = False
        lakes = np.zeros(land.shape, dtype=bool)
        lakes[2:5, 2:5] = True

        self.assertFalse(lake_mask_invariants(land, np.zeros_like(land), lakes))

    def test_rejects_lake_overlap_with_river(self) -> None:
        land = np.ones((8, 8), dtype=bool)
        river = np.zeros(land.shape, dtype=bool)
        lakes = np.zeros(land.shape, dtype=bool)
        river[3, 3] = True
        lakes[1:6, 1:6] = True

        self.assertFalse(lake_mask_invariants(land, river, lakes))

    def test_rejects_small_lake_component(self) -> None:
        land = np.ones((8, 8), dtype=bool)
        lakes = np.zeros(land.shape, dtype=bool)
        lakes[2:5, 2:5] = True
        lakes[6, 6] = True

        self.assertFalse(lake_mask_invariants(land, np.zeros_like(land), lakes))

    def test_rejects_mismatched_mask_dimensions(self) -> None:
        land = np.ones((8, 8), dtype=bool)
        self.assertFalse(
            lake_mask_invariants(land, np.zeros((7, 8), dtype=bool), land)
        )


class RiverTracingTests(unittest.TestCase):
    @staticmethod
    def edge_set(features: list[dict]) -> list[tuple[tuple[int, int], tuple[int, int]]]:
        return [
            (tuple(first), tuple(second))
            for feature in features
            for first, second in zip(
                feature["geometry"]["coordinates"],
                feature["geometry"]["coordinates"][1:],
            )
        ]

    def test_single_river_chain_is_emitted_once(self) -> None:
        land = np.zeros((4, 12), dtype=bool)
        land[1, 1:11] = True
        accumulation = np.zeros(land.shape, dtype=np.uint32)
        accumulation[1, 1:11] = np.arange(1, 11, dtype=np.uint32)
        parent = np.full(land.shape, -1, dtype=np.int32)
        for x in range(1, 10):
            parent[1, x] = 1 * land.shape[1] + x + 1

        stream, features = trace_rivers(accumulation, parent, land, 1, 8)

        self.assertEqual(int(stream.sum()), 10)
        self.assertEqual(len(features), 1)
        self.assertEqual(features[0]["properties"]["end_type"], "outlet")
        self.assertEqual(
            features[0]["geometry"]["coordinates"],
            [[x, 1] for x in range(1, 11)],
        )
        edges = self.edge_set(features)
        self.assertEqual(len(edges), 9)
        self.assertEqual(len(set(edges)), len(edges))

    def test_confluence_at_coast_is_still_classified_as_outlet(self) -> None:
        land = np.zeros((5, 7), dtype=bool)
        land[1, 1] = True
        land[3, 1] = True
        land[2, 3] = True
        accumulation = land.astype(np.uint32)
        parent = np.full(land.shape, -1, dtype=np.int32)
        parent[1, 1] = 2 * land.shape[1] + 3
        parent[3, 1] = 2 * land.shape[1] + 3

        _, features = trace_rivers(accumulation, parent, land, 1, 2)

        self.assertEqual(len(features), 2)
        self.assertEqual(
            [feature["properties"]["end_type"] for feature in features],
            ["outlet", "outlet"],
        )

    def test_confluence_splits_network_without_duplicate_downstream_edges(self) -> None:
        land = np.zeros((5, 12), dtype=bool)
        cells = [(1, 1), (1, 3), (3, 3), (4, 3), (5, 3), (6, 3), (7, 3), (8, 3), (9, 3)]
        for x, z in cells:
            land[z, x] = True
        accumulation = land.astype(np.uint32)
        parent = np.full(land.shape, -1, dtype=np.int32)
        links = {
            (1, 1): (3, 3),
            (1, 3): (3, 3),
            (3, 3): (4, 3),
            (4, 3): (5, 3),
            (5, 3): (6, 3),
            (6, 3): (7, 3),
            (7, 3): (8, 3),
            (8, 3): (9, 3),
        }
        for (x, z), (px, pz) in links.items():
            parent[z, x] = pz * land.shape[1] + px

        _, features = trace_rivers(accumulation, parent, land, 1, 5)

        edges = self.edge_set(features)
        expected = {
            ((1, 1), (3, 3)),
            ((1, 3), (3, 3)),
            ((3, 3), (4, 3)),
            ((4, 3), (5, 3)),
            ((5, 3), (6, 3)),
            ((6, 3), (7, 3)),
            ((7, 3), (8, 3)),
            ((8, 3), (9, 3)),
        }
        self.assertEqual(len(features), 3)
        self.assertEqual(
            sorted(feature["properties"]["end_type"] for feature in features),
            ["confluence", "confluence", "outlet"],
        )
        self.assertEqual(set(edges), expected)
        self.assertEqual(len(edges), len(expected))


class RegionMappingTests(unittest.TestCase):
    @staticmethod
    def polygon_feature(region_id: str, ring: list[list[int]]) -> dict:
        return {
            "type": "Feature",
            "properties": {"id": region_id},
            "geometry": {"type": "Polygon", "coordinates": [ring]},
        }

    def test_overlapping_regions_choose_deepest_polygon_interior(self) -> None:
        rings = [
            [[1, 1], [8, 1], [8, 8], [1, 8], [1, 1]],
            [[4, 1], [14, 1], [14, 8], [4, 8], [4, 1]],
            [[20, 1], [30, 1], [30, 10], [20, 10], [20, 1]],
            [[40, 1], [50, 1], [50, 10], [40, 10], [40, 1]],
            [[60, 1], [70, 1], [70, 10], [60, 10], [60, 1]],
        ]
        atlas = {
            "features": [
                self.polygon_feature(region[0], ring)
                for region, ring in zip(
                    (
                        ("REG-NORTH-FORESTS",),
                        ("REG-EAST-HIGHLANDS",),
                        ("REG-WEST-VALLEYS",),
                        ("REG-CENTRAL-PLAINS",),
                        ("REG-SOUTH-COAST",),
                    ),
                    rings,
                )
            ]
        }
        land = np.ones((1200, 1200), dtype=bool)

        region_ids, _, _ = region_map(atlas, land)

        # This point is in both first and second polygons, but is deeper
        # inside the second one. A first-polygon tie break assigns it wrongly.
        self.assertEqual(int(region_ids[4, 7]), 1)

    def test_uncovered_land_still_uses_nearest_region(self) -> None:
        rings = [
            [[1, 1], [8, 1], [8, 8], [1, 8], [1, 1]],
            [[20, 1], [30, 1], [30, 8], [20, 8], [20, 1]],
            [[40, 1], [50, 1], [50, 8], [40, 8], [40, 1]],
            [[60, 1], [70, 1], [70, 8], [60, 8], [60, 1]],
            [[80, 1], [90, 1], [90, 8], [80, 8], [80, 1]],
        ]
        atlas = {
            "features": [
                self.polygon_feature(region[0], ring)
                for region, ring in zip(
                    (
                        ("REG-NORTH-FORESTS",),
                        ("REG-EAST-HIGHLANDS",),
                        ("REG-WEST-VALLEYS",),
                        ("REG-CENTRAL-PLAINS",),
                        ("REG-SOUTH-COAST",),
                    ),
                    rings,
                )
            ]
        }
        land = np.ones((1200, 1200), dtype=bool)

        region_ids, _, covered = region_map(atlas, land)

        self.assertFalse(bool(covered[4, 15]))
        self.assertEqual(int(region_ids[4, 15]), 1)


    def test_region_weights_cover_distant_unmapped_land(self) -> None:
        rings = [
            [[1, 1], [8, 1], [8, 8], [1, 8], [1, 1]],
            [[20, 1], [30, 1], [30, 8], [20, 8], [20, 1]],
            [[40, 1], [50, 1], [50, 8], [40, 8], [40, 1]],
            [[60, 1], [70, 1], [70, 8], [60, 8], [60, 1]],
            [[80, 1], [90, 1], [90, 8], [80, 8], [80, 1]],
        ]
        region_ids = (
            "REG-NORTH-FORESTS",
            "REG-EAST-HIGHLANDS",
            "REG-WEST-VALLEYS",
            "REG-CENTRAL-PLAINS",
            "REG-SOUTH-COAST",
        )
        atlas = {
            "features": [
                self.polygon_feature(region_id, ring)
                for region_id, ring in zip(region_ids, rings)
            ]
        }
        land = np.ones((1200, 1200), dtype=bool)

        selected, weights, covered = region_map(atlas, land)

        self.assertFalse(bool(covered[500, 500]))
        self.assertAlmostEqual(float(weights[:, 500, 500].sum()), 1.0)
        self.assertEqual(int(np.argmax(weights[:, 500, 500])), int(selected[500, 500]))
        np.testing.assert_allclose(weights[:, land].sum(axis=0), 1.0, atol=1e-6)

class PathfindingTests(unittest.TestCase):
    def test_line_sampling_never_exceeds_requested_step(self) -> None:
        points = sample_line([[0, 0], [15, 0]], step=8.0)
        distances = [
            np.hypot(second[0] - first[0], second[1] - first[1])
            for first, second in zip(points, points[1:])
        ]
        self.assertLessEqual(max(distances), 8.0)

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



class RouteCompletenessTests(unittest.TestCase):
    def test_missing_source_route_result_fails(self) -> None:
        errors = validate_route_completeness({"ROUTE-01": [[0, 0], [1, 0]]}, [], [])
        self.assertTrue(any("no A* result record" in error for error in errors))

    def test_failed_route_requires_reason_and_no_path(self) -> None:
        route_checks = [{"id": "ROUTE-01", "status": "failed", "failure_reason": None}]
        errors = validate_route_completeness({"ROUTE-01": [[0, 0], [1, 0]]}, route_checks, [])
        self.assertTrue(any("no failure reason" in error for error in errors))

    def test_required_route_failure_is_a_qa_error(self) -> None:
        route_checks = [{
            "id": "ROUTE-01", "status": "failed",
            "failure_reason": "no_contiguous_land_path_found",
        }]
        errors = validate_route_completeness(["ROUTE-01"], route_checks, [])
        self.assertTrue(any("could not be routed" in error for error in errors))

    def test_successful_route_requires_exactly_one_path(self) -> None:
        route_checks = [{"id": "ROUTE-01", "status": "success", "failure_reason": None}]
        path = {"type": "Feature", "properties": {
            "id": "ROUTE-01-REVISED-CANDIDATE",
            "annotation": "slope_aware_trade_route_option",
        }, "geometry": {"type": "LineString", "coordinates": [[0, 0], [1, 0]]}}
        self.assertEqual(validate_route_completeness({"ROUTE-01": [[0, 0], [1, 0]]}, route_checks, [path]), [])

    def test_derived_path_must_match_source_endpoints(self) -> None:
        route_checks = [{"id": "ROUTE-01", "status": "success", "failure_reason": None}]
        path = {"type": "Feature", "properties": {
            "id": "ROUTE-01-REVISED-CANDIDATE",
            "annotation": "slope_aware_trade_route_option",
        }, "geometry": {"type": "LineString", "coordinates": [[0, 0], [2, 0]]}}
        errors = validate_route_completeness(
            {"ROUTE-01": [[0, 0], [1, 0]]}, route_checks, [path]
        )
        self.assertTrue(any("endpoints do not match" in error for error in errors))

    def test_each_source_route_requires_its_own_derived_path(self) -> None:
        errors = validate_route_completeness(
            {"ROUTE-01": [[0, 0], [1, 0]], "ROUTE-02": [[0, 0], [1, 0]]},
            [
                {"id": "ROUTE-01", "status": "success", "failure_reason": None},
                {"id": "ROUTE-02", "status": "success", "failure_reason": None},
            ],
            [],
        )
        self.assertEqual(sum("exactly one derived path" in error for error in errors), 2)

    def test_duplicate_paths_for_one_route_fail(self) -> None:
        route_checks = [{"id": "ROUTE-01", "status": "success", "failure_reason": None}]
        path = {"type": "Feature", "properties": {
            "id": "ROUTE-01-REVISED-CANDIDATE",
            "annotation": "slope_aware_trade_route_option",
        }, "geometry": {"type": "LineString", "coordinates": [[0, 0], [1, 0]]}}
        errors = validate_route_completeness({"ROUTE-01": [[0, 0], [1, 0]]}, route_checks, [path, path])
        self.assertTrue(any("exactly one derived path" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
