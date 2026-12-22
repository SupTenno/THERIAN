from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
from scipy.ndimage import label

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build_natural_layers import (
    coastal_land_mask,
    diagonal_flow_connectors,
    drainage_accumulation,
    validate_drainage_accumulation,
    extract_lakes,
    blend_region_ids,
    normalize_region_weights,
    priority_flood,
    REGIONS,
    region_map,
    trace_rivers,
    validate_river_channel_connectivity,
    validate_river_surface_flow,
)


class NaturalLayerRegionTests(unittest.TestCase):
    @staticmethod
    def region_atlas(width, height):
        features = []
        stripe_width = width // len(REGIONS)
        for index, (region_id, _, _) in enumerate(REGIONS):
            x0 = index * stripe_width + 2
            x1 = (index + 1) * stripe_width - 3
            coordinates = [[
                [x0, 2], [x1, 2], [x1, height - 3],
                [x0, height - 3], [x0, 2],
            ]]
            features.append({
                "type": "Feature",
                "properties": {"id": region_id},
                "geometry": {"type": "Polygon", "coordinates": coordinates},
            })
        return {"type": "FeatureCollection", "features": features}

    def test_region_map_integrates_polygons_weights_and_deterministic_transition(self):
        land = np.ones((48, 80), dtype=bool)
        land[:, :2] = False
        atlas = self.region_atlas(80, 48)

        ids, weights, covered = region_map(
            atlas, land, feather_sigma=2.5,
            transition_seed=73, transition_noise_sigma=2.0,
        )
        repeated_ids, repeated_weights, repeated_covered = region_map(
            atlas, land, feather_sigma=2.5,
            transition_seed=73, transition_noise_sigma=2.0,
        )

        self.assertEqual(ids.shape, land.shape)
        self.assertEqual(weights.shape, (len(REGIONS), *land.shape))
        self.assertEqual(covered.shape, land.shape)
        self.assertEqual(set(np.unique(ids[land])), set(range(len(REGIONS))))
        self.assertFalse(np.any(covered[~land]))
        self.assertTrue(np.all(weights[:, ~land] == 0))
        np.testing.assert_allclose(weights[:, land].sum(axis=0), 1.0, atol=1e-5)
        np.testing.assert_array_equal(ids, repeated_ids)
        np.testing.assert_array_equal(weights, repeated_weights)
        np.testing.assert_array_equal(covered, repeated_covered)

    def test_region_map_rejects_invalid_feather_sigma(self):
        land = np.ones((16, 16), dtype=bool)
        atlas = self.region_atlas(16, 16)

        with self.assertRaisesRegex(ValueError, "feather sigma"):
            region_map(atlas, land, feather_sigma=float("nan"))

    def test_region_map_rejects_non_boolean_land_mask(self):
        land = np.ones((48, 80), dtype=np.uint8)
        atlas = self.region_atlas(80, 48)

        with self.assertRaisesRegex(ValueError, "boolean dtype"):
            region_map(atlas, land)

    def test_region_map_rejects_missing_region_polygon(self):
        land = np.ones((16, 16), dtype=bool)
        atlas = self.region_atlas(16, 16)
        atlas["features"].pop()

        with self.assertRaisesRegex(ValueError, "Missing atlas region"):
            region_map(atlas, land)

    def test_region_map_rejects_polygon_without_raster_land_coverage(self):
        land = np.ones((48, 80), dtype=bool)
        atlas = self.region_atlas(80, 48)
        atlas["features"][-1]["geometry"]["coordinates"] = [[
            [1000, 1000], [1010, 1000], [1010, 1010],
            [1000, 1010], [1000, 1000],
        ]]

        with self.assertRaisesRegex(ValueError, "does not cover any land cells"):
            region_map(atlas, land, feather_sigma=2.5)

    def test_region_weights_are_normalized_and_ocean_is_zeroed(self):
        land = np.array([[True, True, False], [True, False, True]])
        nearest = np.array([[0, 1, 0], [1, 0, 1]], dtype=np.uint8)
        weights = np.zeros((2, 2, 3), dtype=np.float32)
        weights[:, 0, 0] = [2.0, 2.0]
        weights[:, 1, 2] = [0.25, 0.75]

        normalized = normalize_region_weights(weights, nearest, land)

        np.testing.assert_allclose(normalized[:, 0, 0], [0.5, 0.5])
        np.testing.assert_allclose(normalized[:, 0, 1], [0.0, 1.0])
        np.testing.assert_allclose(normalized[:, 1, 0], [0.0, 1.0])
        np.testing.assert_allclose(normalized[:, 1, 2], [0.25, 0.75])
        self.assertTrue(np.all(normalized[:, ~land] == 0))
        np.testing.assert_allclose(normalized[:, land].sum(axis=0), 1.0)

    def test_region_weight_normalization_rejects_invalid_inputs(self):
        land = np.ones((2, 2), dtype=bool)
        nearest = np.zeros((2, 2), dtype=np.uint8)
        weights = np.ones((2, 2, 2), dtype=np.float32)

        with self.assertRaisesRegex(ValueError, "finite and nonnegative"):
            invalid = weights.copy()
            invalid[0, 0, 0] = np.nan
            normalize_region_weights(invalid, nearest, land)
        with self.assertRaisesRegex(ValueError, "shapes must match"):
            normalize_region_weights(weights, np.zeros((1, 2)), land)
        with self.assertRaisesRegex(ValueError, "integer dtype"):
            normalize_region_weights(weights, np.zeros((2, 2), dtype=np.float32), land)
        with self.assertRaisesRegex(ValueError, "boolean dtype"):
            normalize_region_weights(weights, nearest, land.astype(np.uint8))

    def test_weighted_region_transition_is_deterministic_and_uses_both_regions(self):
        land = np.ones((64, 64), dtype=bool)
        weights = np.zeros((2, 64, 64), dtype=np.float32)
        weights[0, :, :32] = 1.0
        weights[1, :, 32:] = 1.0
        weights[0, :, 24:40] = np.linspace(1.0, 0.0, 16, dtype=np.float32)
        weights[1, :, 24:40] = 1.0 - weights[0, :, 24:40]

        first = blend_region_ids(weights, land, seed=41, noise_sigma=4.0)
        second = blend_region_ids(weights, land, seed=41, noise_sigma=4.0)

        np.testing.assert_array_equal(first, second)
        self.assertEqual(set(np.unique(first)), {0, 1})
        self.assertTrue(np.all(first[:, :20] == 0))
        self.assertTrue(np.all(first[:, 44:] == 1))

    def test_weighted_region_transition_rejects_land_without_weights(self):
        land = np.ones((3, 3), dtype=bool)
        weights = np.zeros((2, 3, 3), dtype=np.float32)

        with self.assertRaisesRegex(ValueError, "at least one region weight"):
            blend_region_ids(weights, land)
        with self.assertRaisesRegex(ValueError, "finite and positive"):
            blend_region_ids(np.ones((2, 3, 3), dtype=np.float32), land, noise_sigma=float("nan"))
        with self.assertRaisesRegex(ValueError, "boolean dtype"):
            blend_region_ids(np.ones((2, 3, 3), dtype=np.float32), land.astype(np.uint8))

class NaturalLayerHydrologyTests(unittest.TestCase):
    def test_coastal_land_mask_rejects_non_boolean_and_non_2d_inputs(self):
        with self.assertRaisesRegex(ValueError, "boolean dtype"):
            coastal_land_mask(np.ones((4, 4), dtype=np.uint8))
        with self.assertRaisesRegex(ValueError, "two-dimensional"):
            coastal_land_mask(np.ones(4, dtype=bool))

    def test_priority_flood_rejects_non_finite_elevation(self):
        land = np.zeros((5, 5), dtype=bool)
        land[1:4, 1:4] = True
        elevation = np.zeros(land.shape, dtype=np.float32)
        elevation[2, 2] = np.nan

        with self.assertRaisesRegex(ValueError, "NaN or infinite"):
            priority_flood(elevation, land)

    def test_priority_flood_rejects_mismatched_and_non_boolean_masks(self):
        land = np.ones((5, 5), dtype=bool)
        with self.assertRaisesRegex(ValueError, "matching non-empty 2D arrays"):
            priority_flood(np.zeros((4, 5), dtype=np.float32), land)
        with self.assertRaisesRegex(ValueError, "boolean dtype"):
            priority_flood(np.zeros((5, 5), dtype=np.float32), land.astype(np.uint8))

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
        self.assertAlmostEqual(float(filled[3, 3]), 0.0, places=5)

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

    def test_flow_accumulation_qa_confirms_conservation_and_downstream_growth(self):
        land = np.zeros((9, 9), dtype=bool)
        land[1:8, 1:8] = True
        elevation = np.zeros(land.shape, dtype=np.float32)
        _, parent, order = priority_flood(elevation, land)
        accumulation = drainage_accumulation(parent, order, land)

        qa = validate_drainage_accumulation(accumulation, parent, land)

        self.assertTrue(qa["flow_parent_links_valid"])
        self.assertEqual(qa["flow_parent_accumulation_violations"], 0)
        self.assertEqual(qa["flow_outlet_accumulation_cells"], int(land.sum()))
        self.assertTrue(qa["flow_accumulation_conserved"])
        self.assertTrue(qa["flow_accumulation_cells_valid"])

    def test_flow_accumulation_qa_detects_broken_parent_accumulation(self):
        land = np.zeros((9, 9), dtype=bool)
        land[1:8, 1:8] = True
        elevation = np.zeros(land.shape, dtype=np.float32)
        _, parent, order = priority_flood(elevation, land)
        accumulation = drainage_accumulation(parent, order, land)
        child_z, child_x = next(
            (z, x) for z, x in zip(*np.nonzero(land & (parent >= 0)))
        )
        parent_index = int(parent[child_z, child_x])
        parent_z, parent_x = divmod(parent_index, land.shape[1])
        accumulation[parent_z, parent_x] = 0

        qa = validate_drainage_accumulation(accumulation, parent, land)

        self.assertGreater(qa["flow_parent_accumulation_violations"], 0)
        self.assertFalse(qa["flow_accumulation_cells_valid"])

    def test_traced_river_network_splits_at_confluences_without_duplicate_edges(self):
        land = np.ones((5, 5), dtype=bool)
        parent = np.full(land.shape, -1, dtype=np.int32)
        accumulation = np.zeros(land.shape, dtype=np.uint32)

        # Two tributaries join at (3, 2), then continue to a coastal outlet.
        parent[3, 3] = 2 * 5 + 3
        parent[2, 2] = 2 * 5 + 3
        parent[2, 3] = 1 * 5 + 3
        parent[1, 3] = 3
        accumulation[3, 3] = 2
        accumulation[2, 2] = 2
        accumulation[2, 3] = 4
        accumulation[1, 3] = 4
        accumulation[0, 3] = 4

        stream, features = trace_rivers(
            accumulation,
            parent,
            land,
            threshold=2,
            major_threshold=3,
        )

        self.assertEqual(int(stream.sum()), 5)
        self.assertEqual(len(features), 3)
        edges = []
        by_start = {}
        for feature in features:
            coordinates = feature["geometry"]["coordinates"]
            props = feature["properties"]
            by_start[tuple(coordinates[0])] = props
            self.assertGreaterEqual(len(coordinates), 2)
            for first, second in zip(coordinates, coordinates[1:]):
                x1, z1 = first
                x2, z2 = second
                self.assertEqual(parent[z1, x1], z2 * 5 + x2)
                edges.append((tuple(first), tuple(second)))
        self.assertEqual(len(edges), len(set(edges)))
        self.assertEqual(by_start[(3, 3)]["termination"], "confluence")
        self.assertEqual(by_start[(2, 2)]["termination"], "confluence")
        self.assertEqual(by_start[(3, 2)]["termination"], "coast_outlet")
        self.assertEqual(by_start[(3, 3)]["class"], "tributary")
        self.assertEqual(by_start[(2, 2)]["class"], "tributary")
        self.assertEqual(by_start[(3, 2)]["class"], "major")

    def test_randomized_river_segments_cover_each_stream_edge_exactly_once(self):
        for seed in range(20):
            with self.subTest(seed=seed):
                rng = np.random.default_rng(seed)
                land = np.zeros((32, 32), dtype=bool)
                land[1:-1, 1:-1] = True
                elevation = rng.normal(0.0, 12.0, land.shape).astype(np.float32)

                _, parent, order = priority_flood(elevation, land)
                accumulation = drainage_accumulation(parent, order, land)
                threshold = int(rng.integers(1, 40))
                stream, features = trace_rivers(
                    accumulation, parent, land,
                    threshold=threshold, major_threshold=1000,
                )

                expected_edges = set()
                for z, x in zip(*np.nonzero(stream)):
                    parent_index = int(parent[z, x])
                    if parent_index >= 0:
                        parent_z, parent_x = divmod(parent_index, land.shape[1])
                        if stream[parent_z, parent_x]:
                            expected_edges.add(((x, z), (parent_x, parent_z)))

                actual_edges = []
                for feature in features:
                    coordinates = feature["geometry"]["coordinates"]
                    self.assertGreaterEqual(len(coordinates), 2)
                    for first, second in zip(coordinates, coordinates[1:]):
                        x, z = first
                        parent_x, parent_z = second
                        self.assertEqual(
                            int(parent[z, x]),
                            parent_z * land.shape[1] + parent_x,
                        )
                        actual_edges.append((tuple(first), tuple(second)))

                self.assertEqual(len(actual_edges), len(set(actual_edges)))
                self.assertEqual(set(actual_edges), expected_edges)

    def test_traced_river_segments_from_priority_flood_reach_coastal_outlets(self):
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
        outlet_segments = [
            feature for feature in features
            if feature["properties"]["termination"] == "coast_outlet"
        ]
        self.assertTrue(outlet_segments)
        for feature in outlet_segments:
            x, z = feature["geometry"]["coordinates"][-1]
            self.assertTrue(coast[z, x])
            self.assertEqual(parent[z, x], -1)

    def test_diagonal_flow_edge_gets_one_lowest_land_connector(self):
        land = np.ones((4, 4), dtype=bool)
        stream = np.zeros(land.shape, dtype=bool)
        stream[1, 1] = True
        stream[2, 2] = True
        parent = np.full(land.shape, -1, dtype=np.int32)
        parent[1, 1] = 2 * 4 + 2
        elevation = np.zeros(land.shape, dtype=np.float32)
        elevation[1, 2] = 8.0
        elevation[2, 1] = 3.0

        connectors = diagonal_flow_connectors(stream, parent, land, elevation)

        self.assertEqual(int(connectors.sum()), 1)
        self.assertTrue(connectors[2, 1])
        _, components = label(stream | connectors, structure=np.array([
            [0, 1, 0],
            [1, 1, 1],
            [0, 1, 0],
        ]))
        self.assertEqual(components, 1)

    def test_diagonal_flow_does_not_add_connector_when_orthogonal_stream_exists(self):
        land = np.ones((4, 4), dtype=bool)
        stream = np.zeros(land.shape, dtype=bool)
        stream[1, 1] = True
        stream[2, 2] = True
        stream[1, 2] = True
        parent = np.full(land.shape, -1, dtype=np.int32)
        parent[1, 1] = 2 * 4 + 2
        elevation = np.zeros(land.shape, dtype=np.float32)

        connectors = diagonal_flow_connectors(stream, parent, land, elevation)

        self.assertFalse(np.any(connectors))

    def test_diagonal_flow_connector_never_uses_water(self):
        land = np.ones((4, 4), dtype=bool)
        stream = np.zeros(land.shape, dtype=bool)
        stream[1, 1] = True
        stream[2, 2] = True
        land[1, 2] = False
        parent = np.full(land.shape, -1, dtype=np.int32)
        parent[1, 1] = 2 * 4 + 2
        elevation = np.zeros(land.shape, dtype=np.float32)

        connectors = diagonal_flow_connectors(stream, parent, land, elevation)

        self.assertFalse(connectors[1, 2])
        self.assertTrue(connectors[2, 1])
        self.assertFalse(np.any(connectors & ~land))

    def test_river_surface_flow_accepts_nonincreasing_water_levels(self):
        stream = np.zeros((5, 5), dtype=bool)
        stream[1, 1] = True
        stream[2, 2] = True
        stream[3, 2] = True
        parent = np.full((5, 5), -1, dtype=np.int32)
        parent[1, 1] = 2 * 5 + 2
        parent[2, 2] = 3 * 5 + 2
        filled = np.zeros((5, 5), dtype=np.float32)
        filled[1, 1] = 18.0
        filled[2, 2] = 16.0
        filled[3, 2] = 15.0

        qa = validate_river_surface_flow(stream, parent, filled)

        self.assertTrue(qa["river_surface_parent_links_valid"])
        self.assertTrue(qa["river_surface_flow_nonincreasing"])
        self.assertEqual(qa["river_surface_flow_links_checked"], 2)
        self.assertEqual(qa["river_surface_flow_uphill_violations"], 0)
        self.assertEqual(qa["river_surface_flow_max_block_drop"], 2)

    def test_river_surface_flow_detects_uphill_block_step(self):
        stream = np.zeros((4, 4), dtype=bool)
        stream[1, 1] = True
        stream[2, 2] = True
        parent = np.full((4, 4), -1, dtype=np.int32)
        parent[1, 1] = 2 * 4 + 2
        filled = np.zeros((4, 4), dtype=np.float32)
        filled[1, 1] = 12.0
        filled[2, 2] = 13.0

        qa = validate_river_surface_flow(stream, parent, filled)

        self.assertTrue(qa["river_surface_parent_links_valid"])
        self.assertFalse(qa["river_surface_flow_nonincreasing"])
        self.assertEqual(qa["river_surface_flow_uphill_violations"], 1)

    def test_river_surface_flow_rejects_nonadjacent_parent_link(self):
        stream = np.zeros((5, 5), dtype=bool)
        stream[1, 1] = True
        stream[3, 3] = True
        parent = np.full((5, 5), -1, dtype=np.int32)
        parent[1, 1] = 3 * 5 + 3
        filled = np.zeros((5, 5), dtype=np.float32)

        qa = validate_river_surface_flow(stream, parent, filled)

        self.assertFalse(qa["river_surface_parent_links_valid"])
        self.assertFalse(qa["river_surface_flow_nonincreasing"])

    def test_river_channel_connectivity_accepts_cardinal_and_diagonal_edges(self):
        land = np.ones((5, 5), dtype=bool)
        stream = np.zeros_like(land)
        stream[1, 1] = True
        stream[2, 2] = True
        stream[3, 2] = True
        parent = np.full(land.shape, -1, dtype=np.int32)
        parent[1, 1] = 2 * 5 + 2
        parent[2, 2] = 3 * 5 + 2
        river = stream.copy()
        river[1, 2] = True
        lakes = np.zeros_like(land)

        qa = validate_river_channel_connectivity(stream, parent, river, lakes, land)

        self.assertTrue(qa["river_channel_masks_valid"])
        self.assertTrue(qa["river_parent_links_valid"])
        self.assertTrue(qa["river_channel_edges_face_connected"])
        self.assertEqual(qa["river_channel_edges_checked"], 2)
        self.assertEqual(qa["river_diagonal_edges_checked"], 1)
        self.assertEqual(qa["river_channel_edge_violations"], 0)

    def test_river_channel_connectivity_detects_diagonal_gap(self):
        land = np.ones((4, 4), dtype=bool)
        stream = np.zeros_like(land)
        stream[1, 1] = True
        stream[2, 2] = True
        parent = np.full(land.shape, -1, dtype=np.int32)
        parent[1, 1] = 2 * 4 + 2
        qa = validate_river_channel_connectivity(
            stream, parent, stream.copy(), np.zeros_like(land), land
        )
        self.assertFalse(qa["river_channel_edges_face_connected"])
        self.assertEqual(qa["river_channel_edge_violations"], 1)

    def test_river_channel_connectivity_allows_flow_to_enter_a_lake(self):
        land = np.ones((4, 4), dtype=bool)
        stream = np.zeros_like(land)
        stream[1, 1] = True
        stream[1, 2] = True
        parent = np.full(land.shape, -1, dtype=np.int32)
        parent[1, 1] = 1 * 4 + 2
        lakes = np.zeros_like(land)
        lakes[1, 2] = True
        river = np.zeros_like(land)
        river[1, 1] = True
        qa = validate_river_channel_connectivity(stream, parent, river, lakes, land)
        self.assertTrue(qa["river_channel_edges_face_connected"])
        self.assertEqual(qa["river_lake_transition_edges"], 1)
        self.assertEqual(qa["river_channel_edges_checked"], 0)

    def test_lake_extraction_keeps_diagonal_basins_separate(self):
        land = np.ones((8, 8), dtype=bool)
        depression = np.zeros(land.shape, dtype=np.float32)
        depression[2:4, 2:4] = 4.0
        depression[4:6, 4:6] = 5.0

        lakes, features, candidate_count = extract_lakes(
            depression, land, min_depth=2.5, min_area=4
        )

        self.assertEqual(candidate_count, 2)
        self.assertEqual(len(features), 2)
        self.assertEqual(int(lakes.sum()), 8)
        self.assertEqual([item["area_blocks"] for item in features], [4, 4])
        self.assertEqual(features[0]["centroid_xz"], [2.5, 2.5])
        self.assertEqual(features[1]["centroid_xz"], [4.5, 4.5])

    def test_lake_extraction_rejects_small_and_shallow_components(self):
        land = np.ones((8, 8), dtype=bool)
        depression = np.zeros(land.shape, dtype=np.float32)
        depression[1:3, 1:3] = 2.0
        depression[5, 5] = 8.0

        lakes, features, candidate_count = extract_lakes(
            depression, land, min_depth=2.5, min_area=4
        )

        self.assertEqual(candidate_count, 1)
        self.assertEqual(features, [])
        self.assertFalse(np.any(lakes))

    def test_lake_extraction_never_includes_ocean_cells(self):
        land = np.ones((8, 8), dtype=bool)
        land[3, 3] = False
        depression = np.full(land.shape, 5.0, dtype=np.float32)

        lakes, features, _ = extract_lakes(
            depression, land, min_depth=2.5, min_area=4
        )

        self.assertFalse(lakes[3, 3])
        self.assertTrue(np.all(lakes <= land))
        self.assertEqual(int(lakes.sum()), int(land.sum()) - 1)

    def test_lake_extraction_rejects_invalid_inputs(self):
        land = np.ones((4, 4), dtype=bool)
        depression = np.zeros((3, 4), dtype=np.float32)

        with self.assertRaisesRegex(ValueError, "matching non-empty 2D arrays"):
            extract_lakes(depression, land)
        with self.assertRaisesRegex(ValueError, "matching non-empty 2D arrays"):
            extract_lakes(np.zeros((0, 4), dtype=np.float32), np.zeros((0, 4), dtype=bool))
        with self.assertRaisesRegex(ValueError, "finite positive number"):
            extract_lakes(np.zeros_like(land, dtype=np.float32), land, min_depth=True)
        with self.assertRaisesRegex(ValueError, "finite positive number"):
            extract_lakes(np.zeros_like(land, dtype=np.float32), land, min_depth="2.5")
        with self.assertRaisesRegex(ValueError, "positive integer"):
            extract_lakes(np.zeros_like(land, dtype=np.float32), land, min_area=0)
        with self.assertRaisesRegex(ValueError, "positive integer"):
            extract_lakes(np.zeros_like(land, dtype=np.float32), land, min_area=1.5)
        with self.assertRaisesRegex(ValueError, "positive integer"):
            extract_lakes(np.zeros_like(land, dtype=np.float32), land, min_area=True)
        with self.assertRaisesRegex(ValueError, "finite and positive"):
            extract_lakes(np.zeros_like(land, dtype=np.float32), land, min_depth=float("nan"))
        with self.assertRaisesRegex(ValueError, "numeric dtype"):
            extract_lakes(np.full((4, 4), "1"), np.ones((4, 4), dtype=bool))
        with self.assertRaisesRegex(ValueError, "matching 2D arrays"):
            extract_lakes(np.zeros(4, dtype=np.float32), np.ones(4, dtype=bool))
        with self.assertRaisesRegex(ValueError, "boolean dtype"):
            extract_lakes(np.zeros((4, 4), dtype=np.float32), np.ones((4, 4), dtype=np.uint8))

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
