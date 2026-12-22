from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ci"))

from build_natural_layers import (
    build_settlement_suitability,
    build_tree_layers,
    coastal_land_mask,
    drainage_accumulation,
    extract_lakes,
    normalize_region_weights,
    priority_flood,
    trace_rivers,
)
from build_spatial_annotations import assess_site_access, astar_land, sample_line
from validate_spatial_annotations import validate_route_completeness


class HydrologyTests(unittest.TestCase):
    def test_coastal_mask_does_not_wrap_at_raster_edges(self) -> None:
        land = np.ones((5, 5), dtype=bool)
        land[:, 4] = False
        coast = coastal_land_mask(land)
        self.assertFalse(coast[2, 0])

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

    def test_drainage_accumulation_sums_branching_upstream_cells(self) -> None:
        land = np.zeros((4, 4), dtype=bool)
        land[1, 1] = land[1, 2] = land[2, 1] = land[2, 2] = True
        parent = np.full((4, 4), -1, dtype=np.int32)
        parent[1, 2] = 1 * 4 + 1
        parent[2, 1] = 1 * 4 + 1
        parent[2, 2] = 1 * 4 + 2
        order = np.array([5, 6, 9, 10], dtype=np.int32)

        accumulation = drainage_accumulation(parent, order, land)

        self.assertEqual(int(accumulation[1, 1]), 4)
        self.assertEqual(int(accumulation[1, 2]), 2)
        self.assertEqual(int(accumulation[2, 1]), 1)
        self.assertEqual(int(accumulation[2, 2]), 1)
        self.assertEqual(int(accumulation[~land].sum()), 0)

    def test_trace_rivers_follows_parent_chain_to_coastal_outlet(self) -> None:
        land = np.zeros((10, 10), dtype=bool)
        land[1:9, 1:9] = True
        parent = np.full((10, 10), -1, dtype=np.int32)
        accumulation = np.zeros((10, 10), dtype=np.uint32)
        for z in range(1, 8):
            parent[z, 4] = (z + 1) * 10 + 4
            accumulation[z, 4] = z + 9
        accumulation[8, 4] = 17

        stream, features = trace_rivers(
            accumulation, parent, land, threshold=10, major_threshold=15
        )

        self.assertEqual(int(stream.sum()), 8)
        self.assertEqual(len(features), 1)
        feature = features[0]
        self.assertEqual(feature["properties"]["class"], "major")
        self.assertEqual(feature["properties"]["peak_accumulation_cells"], 17)
        self.assertEqual(feature["geometry"]["coordinates"][0], [4, 1])
        self.assertEqual(feature["geometry"]["coordinates"][-1], [4, 8])
        self.assertEqual(int(parent[8, 4]), -1)
        self.assertTrue(all(land[z, x] for x, z in feature["geometry"]["coordinates"]))

    def test_trace_rivers_classifies_below_major_threshold_as_tributary(self) -> None:
        land = np.zeros((10, 10), dtype=bool)
        land[1:9, 1:9] = True
        parent = np.full((10, 10), -1, dtype=np.int32)
        accumulation = np.zeros((10, 10), dtype=np.uint32)
        for z in range(1, 8):
            parent[z, 4] = (z + 1) * 10 + 4
            accumulation[z, 4] = z + 9
        accumulation[8, 4] = 17

        _, features = trace_rivers(
            accumulation, parent, land, threshold=10, major_threshold=18
        )

        self.assertEqual(len(features), 1)
        self.assertEqual(features[0]["properties"]["class"], "tributary")


    def test_lake_detection_rejects_shallow_depressions(self) -> None:
        elevation = np.zeros((12, 12), dtype=np.float32)
        filled = elevation.copy()
        land = np.ones((12, 12), dtype=bool)
        filled[2:8, 2:8] = 2.49

        lakes, features, depression = extract_lakes(filled, elevation, land)

        self.assertEqual(int(lakes.sum()), 0)
        self.assertEqual(features, [])
        self.assertAlmostEqual(float(depression[3, 3]), 2.49, places=5)

    def test_lake_detection_rejects_components_below_minimum_area(self) -> None:
        elevation = np.zeros((12, 12), dtype=np.float32)
        filled = elevation.copy()
        land = np.ones((12, 12), dtype=bool)
        filled[2:6, 2:7] = 3.0

        lakes, features, _ = extract_lakes(filled, elevation, land, min_area=24)

        self.assertEqual(int(lakes.sum()), 0)
        self.assertEqual(features, [])

    def test_lake_detection_keeps_disconnected_valid_components_separate(self) -> None:
        elevation = np.zeros((20, 20), dtype=np.float32)
        filled = elevation.copy()
        land = np.ones((20, 20), dtype=bool)
        filled[2:7, 2:7] = 4.0
        filled[12:17, 12:17] = 6.0

        lakes, features, _ = extract_lakes(filled, elevation, land)

        self.assertEqual(int(lakes.sum()), 50)
        self.assertEqual(len(features), 2)
        self.assertEqual([item["id"] for item in features], ["LAKE-01", "LAKE-02"])
        self.assertEqual([item["area_blocks"] for item in features], [25, 25])
        self.assertEqual([item["max_fill_depth"] for item in features], [4.0, 6.0])

    def test_lake_detection_never_marks_cells_outside_land(self) -> None:
        elevation = np.zeros((12, 12), dtype=np.float32)
        filled = elevation.copy()
        land = np.ones((12, 12), dtype=bool)
        land[2:8, 2:8] = False
        filled[2:8, 2:8] = 5.0

        lakes, features, _ = extract_lakes(filled, elevation, land)

        self.assertEqual(int(lakes.sum()), 0)
        self.assertEqual(features, [])

    def test_lake_detection_rejects_incompatible_array_shapes(self) -> None:
        with self.assertRaisesRegex(ValueError, "identical shapes"):
            extract_lakes(
                np.zeros((4, 4)), np.zeros((4, 5)), np.ones((4, 4), dtype=bool)
            )


    def test_region_weights_sum_to_one_on_land(self) -> None:
        weights = np.array([
            [[0.2, 0.0], [0.1, 0.0]],
            [[0.8, 0.0], [0.9, 0.0]],
        ], dtype=np.float32)
        ids = np.array([[0, 1], [1, 0]], dtype=np.uint8)
        land = np.array([[True, True], [True, False]])

        result = normalize_region_weights(weights, ids, land)

        np.testing.assert_allclose(result[:, land].sum(axis=0), 1.0)
        self.assertTrue(np.all(result[:, ~land] == 0.0))

    def test_region_weights_fall_back_to_nearest_region_on_zero_sum(self) -> None:
        weights = np.zeros((3, 2, 2), dtype=np.float32)
        ids = np.array([[2, 1], [0, 2]], dtype=np.uint8)
        land = np.ones((2, 2), dtype=bool)

        result = normalize_region_weights(weights, ids, land)

        for z in range(2):
            for x in range(2):
                self.assertEqual(float(result[ids[z, x], z, x]), 1.0)
                self.assertEqual(float(result[:, z, x].sum()), 1.0)

    def test_region_weights_reject_invalid_region_id_on_land(self) -> None:
        weights = np.zeros((2, 2, 2), dtype=np.float32)
        ids = np.array([[0, 2], [1, 0]], dtype=np.uint8)
        land = np.ones((2, 2), dtype=bool)

        with self.assertRaisesRegex(ValueError, "existing region ID"):
            normalize_region_weights(weights, ids, land)

    def test_region_weights_reject_mismatched_shapes(self) -> None:
        weights = np.zeros((2, 2, 2), dtype=np.float32)
        ids = np.zeros((2, 2), dtype=np.uint8)
        land = np.ones((2, 3), dtype=bool)

        with self.assertRaisesRegex(ValueError, "shape"):
            normalize_region_weights(weights, ids, land)


    def test_region_weights_reject_negative_values(self) -> None:
        weights = np.zeros((2, 2, 2), dtype=np.float32)
        weights[0, 0, 0] = -0.1
        ids = np.zeros((2, 2), dtype=np.uint8)
        land = np.ones((2, 2), dtype=bool)

        with self.assertRaisesRegex(ValueError, "finite and non-negative"):
            normalize_region_weights(weights, ids, land)


    def test_tree_layers_are_deterministic_for_same_seed(self) -> None:
        shape = (32, 32)
        height = np.full(shape, 20.0, dtype=np.float32)
        land = np.ones(shape, dtype=bool)
        regions = np.zeros(shape, dtype=np.uint8)
        rivers = np.zeros(shape, dtype=bool)
        lakes = np.zeros(shape, dtype=bool)

        first, first_species, _ = build_tree_layers(height, land, regions, rivers, lakes)
        second, second_species, _ = build_tree_layers(height, land, regions, rivers, lakes)

        np.testing.assert_array_equal(first, second)
        np.testing.assert_array_equal(first_species, second_species)
        self.assertGreater(int(first.sum()), 0)

    def test_tree_layers_exclude_water_rivers_lakes_and_chunk_edges(self) -> None:
        shape = (32, 32)
        height = np.full(shape, 20.0, dtype=np.float32)
        land = np.ones(shape, dtype=bool)
        land[0, :] = False
        regions = np.zeros(shape, dtype=np.uint8)
        rivers = np.zeros(shape, dtype=bool)
        rivers[8:24, 8] = True
        lakes = np.zeros(shape, dtype=bool)
        lakes[18:22, 18:22] = True

        trees, species, _ = build_tree_layers(height, land, regions, rivers, lakes)

        self.assertFalse(np.any(trees[~land]))
        self.assertFalse(np.any(trees[rivers]))
        self.assertFalse(np.any(trees[lakes]))
        self.assertFalse(np.any(trees[:, :3]))
        self.assertFalse(np.any(trees[:, 13:19]))
        self.assertFalse(np.any(trees[:, 29:]))
        self.assertTrue(np.all(species[trees] == 1))
        self.assertTrue(np.all(species[~trees] == 0))

    def test_tree_layers_exclude_out_of_range_heights_and_steep_slopes(self) -> None:
        shape = (32, 32)
        height = np.full(shape, 20.0, dtype=np.float32)
        height[:, 16:] = np.arange(16, dtype=np.float32)[None, :] * 20.0 + 20.0
        height[:, :4] = 5.0
        land = np.ones(shape, dtype=bool)
        regions = np.zeros(shape, dtype=np.uint8)
        rivers = np.zeros(shape, dtype=bool)
        lakes = np.zeros(shape, dtype=bool)

        trees, _, slope = build_tree_layers(height, land, regions, rivers, lakes)

        self.assertFalse(np.any(trees[height <= 8]))
        self.assertFalse(np.any(trees[height >= 58]))
        self.assertFalse(np.any(trees[slope >= 0.14]))

    def test_tree_layers_reject_invalid_region_ids(self) -> None:
        shape = (4, 4)
        height = np.full(shape, 20.0, dtype=np.float32)
        land = np.ones(shape, dtype=bool)
        regions = np.zeros(shape, dtype=np.uint8)
        regions[1, 1] = 5
        empty = np.zeros(shape, dtype=bool)

        with self.assertRaisesRegex(ValueError, "five region IDs"):
            build_tree_layers(height, land, regions, empty, empty)


    def test_settlement_suitability_excludes_water_rivers_lakes_and_steep_cells(self) -> None:
        shape = (24, 24)
        height = np.full(shape, 20.0, dtype=np.float32)
        land = np.ones(shape, dtype=bool)
        slope = np.zeros(shape, dtype=np.float32)
        rivers = np.zeros(shape, dtype=bool)
        lakes = np.zeros(shape, dtype=bool)
        land[0, :] = False
        rivers[10, 4:20] = True
        lakes[15:18, 15:18] = True
        slope[5, :] = 0.2

        mask, _, _ = build_settlement_suitability(
            height, land, slope, rivers, lakes, water_buffer=1.0
        )

        self.assertFalse(np.any(mask[~land]))
        self.assertFalse(np.any(mask[rivers]))
        self.assertFalse(np.any(mask[lakes]))
        self.assertFalse(np.any(mask[slope > 0.08]))

    def test_settlement_suitability_returns_only_components_over_minimum_area(self) -> None:
        shape = (30, 30)
        height = np.full(shape, 20.0, dtype=np.float32)
        land = np.zeros(shape, dtype=bool)
        slope = np.zeros(shape, dtype=np.float32)
        water = np.zeros(shape, dtype=bool)
        land[3:8, 3:8] = True
        land[18:20, 18:20] = True

        mask, patches, _ = build_settlement_suitability(
            height, land, slope, water, water, water_buffer=0.0, min_patch_area=10
        )

        self.assertEqual(len(patches), 1)
        self.assertEqual(patches[0]["area_cells"], 25)
        self.assertEqual(int(mask.sum()), 25)
        self.assertGreaterEqual(patches[0]["area_cells"], 10)

    def test_settlement_suitability_rejects_mismatched_shapes(self) -> None:
        with self.assertRaisesRegex(ValueError, "share a 2D shape"):
            build_settlement_suitability(
                np.zeros((4, 4)), np.ones((4, 4), dtype=bool),
                np.zeros((4, 3)), np.zeros((4, 4), dtype=bool),
                np.zeros((4, 4), dtype=bool)
            )

    def test_settlement_suitability_rejects_invalid_thresholds(self) -> None:
        shape = (4, 4)
        height = np.ones(shape)
        land = np.ones(shape, dtype=bool)
        slope = np.zeros(shape)
        water = np.zeros(shape, dtype=bool)
        with self.assertRaisesRegex(ValueError, "Invalid settlement suitability thresholds"):
            build_settlement_suitability(height, land, slope, water, water,
                                         min_height=10, max_height=10)

    def test_settlement_suitability_rejects_non_finite_land_values(self) -> None:
        shape = (4, 4)
        height = np.ones(shape)
        height[1, 1] = np.nan
        land = np.ones(shape, dtype=bool)
        slope = np.zeros(shape)
        water = np.zeros(shape, dtype=bool)
        with self.assertRaisesRegex(ValueError, "must be finite"):
            build_settlement_suitability(height, land, slope, water, water)


    def test_site_access_finds_path_to_existing_settlement(self) -> None:
        walkable = np.ones((12, 12), dtype=bool)
        slope = np.zeros((12, 12), dtype=np.float32)
        candidates = [{"id": "SITE-01", "coordinates": [1, 1]}]
        settlements = [{"id": "SET-01", "coordinates": [9, 9]}]

        result = assess_site_access(candidates, settlements, walkable, slope)

        self.assertEqual(result[0]["status"], "connected_to_existing_settlement")
        self.assertEqual(result[0]["reachable_settlement_id"], "SET-01")
        self.assertEqual(result[0]["path"][0], [1, 1])
        self.assertEqual(result[0]["path"][-1], [9, 9])
        self.assertGreater(result[0]["path_length_cells"], 0)

    def test_site_access_does_not_assume_bridge_across_water(self) -> None:
        walkable = np.ones((12, 12), dtype=bool)
        walkable[:, 5] = False
        slope = np.zeros((12, 12), dtype=np.float32)
        candidates = [{"id": "SITE-01", "coordinates": [2, 5]}]
        settlements = [{"id": "SET-01", "coordinates": [9, 5]}]

        result = assess_site_access(candidates, settlements, walkable, slope)

        self.assertEqual(result[0]["status"], "no_land_only_path_to_existing_settlement")
        self.assertIsNone(result[0]["reachable_settlement_id"])

    def test_site_access_does_not_snap_candidate_endpoint(self) -> None:
        walkable = np.ones((8, 8), dtype=bool)
        walkable[2, 2] = False
        slope = np.zeros((8, 8), dtype=np.float32)
        candidates = [{"id": "SITE-01", "coordinates": [2, 2]}]
        settlements = [{"id": "SET-01", "coordinates": [6, 6]}]

        result = assess_site_access(candidates, settlements, walkable, slope)

        self.assertEqual(result[0]["status"], "candidate_endpoint_not_walkable")
        self.assertIsNone(result[0]["reachable_settlement_id"])

    def test_site_access_reports_no_existing_settlements(self) -> None:
        walkable = np.ones((8, 8), dtype=bool)
        slope = np.zeros((8, 8), dtype=np.float32)
        candidates = [{"id": "SITE-01", "coordinates": [2, 2]}]

        result = assess_site_access(candidates, [], walkable, slope)

        self.assertEqual(result[0]["status"], "no_land_only_path_to_existing_settlement")


    def test_astar_cannot_cross_river_cells_when_water_is_blocked(self) -> None:
        land = np.ones((12, 12), dtype=bool)
        land[:, 5] = False  # route_walkable = land & ~freshwater
        slope = np.zeros((12, 12), dtype=np.float32)

        path = astar_land((2, 5), (9, 5), land, slope)

        self.assertEqual(path, [])

    def test_astar_does_not_cut_diagonal_between_blocked_cells(self) -> None:
        land = np.ones((2, 2), dtype=bool)
        land[0, 1] = False
        land[1, 0] = False
        slope = np.zeros((2, 2), dtype=np.float32)

        path = astar_land((0, 0), (1, 1), land, slope)

        self.assertEqual(path, [])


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
