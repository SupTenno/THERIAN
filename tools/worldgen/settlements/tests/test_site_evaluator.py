import unittest

from tools.worldgen.settlements.site_evaluator import (
    SiteRules, TerrainCell, assess_footprint, build_water_distance_field,
)


def flat_terrain(x0=-8, x1=8, z0=-8, z1=8):
    terrain = {
        (x, z): TerrainCell(x, z, 64, "plains")
        for x in range(x0, x1 + 1)
        for z in range(z0, z1 + 1)
    }
    # Keep a nearby water feature outside all test footprints.
    terrain[(-6, 0)] = TerrainCell(-6, 0, 63, "river", water=True)
    return terrain


class SiteEvaluatorTests(unittest.TestCase):
    def test_accepts_flat_complete_footprint(self):
        result = assess_footprint(0, 0, 5, 7, flat_terrain())
        self.assertTrue(result.accepted)
        self.assertEqual(result.checked_cells, 35)
        self.assertEqual(result.min_height, 64)
        self.assertEqual(result.max_height, 64)

    def test_rejects_height_variation_anywhere_in_footprint(self):
        terrain = flat_terrain()
        terrain[(2, 0)] = TerrainCell(2, 0, 70, "plains")
        result = assess_footprint(0, 0, 5, 5, terrain)
        self.assertIn("height_variation_exceeded", result.reasons)

    def test_rejects_height_step_on_each_footprint_boundary(self):
        boundary_steps = {
            "north": (0, -2),
            "south": (0, 2),
            "west": (-2, 0),
            "east": (2, 0),
        }
        for side, position in boundary_steps.items():
            with self.subTest(side=side):
                terrain = flat_terrain()
                terrain[position] = TerrainCell(
                    position[0], position[1], 66, "plains"
                )
                result = assess_footprint(
                    0, 0, 3, 3, terrain,
                    SiteRules(max_adjacent_height_delta=1),
                )
                self.assertIn("local_slope_exceeded", result.reasons)

    def test_rejects_missing_neighbor_at_footprint_boundary(self):
        terrain = flat_terrain()
        del terrain[(0, -2)]
        result = assess_footprint(0, 0, 3, 3, terrain)
        self.assertIn("terrain_data_missing", result.reasons)

    def test_rejects_river_crossing_inside_footprint(self):
        terrain = flat_terrain()
        terrain[(0, 0)] = TerrainCell(0, 0, 64, "plains", river=True)
        result = assess_footprint(0, 0, 3, 3, terrain)
        self.assertIn("water_or_river_intersection", result.reasons)

    def test_rejects_missing_cells_instead_of_nearest_sample_fallback(self):
        terrain = flat_terrain()
        del terrain[(1, 1)]
        result = assess_footprint(0, 0, 3, 3, terrain)
        self.assertFalse(result.accepted)
        self.assertEqual(result.reasons, ("terrain_data_missing",))

    def test_inland_site_does_not_require_water_by_default(self):
        terrain = {
            (x, z): TerrainCell(x, z, 64, "plains")
            for x in range(-4, 5) for z in range(-4, 5)
        }
        result = assess_footprint(0, 0, 3, 3, terrain)
        self.assertTrue(result.accepted)
        self.assertEqual(result.water_distance, float("inf"))

    def test_optional_max_water_distance_is_enforced(self):
        terrain = {
            (x, z): TerrainCell(x, z, 64, "plains")
            for x in range(-4, 5) for z in range(-4, 5)
        }
        result = assess_footprint(
            0, 0, 3, 3, terrain, SiteRules(max_water_distance=20)
        )
        self.assertIn("water_too_far", result.reasons)

    def test_water_clearance_uses_nearest_footprint_edge(self):
        terrain = flat_terrain(x0=-12, x1=12, z0=-12, z1=12)
        # The centre is far enough away, but the edge of this wide footprint
        # is too close to the water feature.
        terrain[(6, 0)] = TerrainCell(6, 0, 63, "river", water=True)
        result = assess_footprint(
            0, 0, 9, 3, terrain,
            SiteRules(min_water_clearance=4, max_water_distance=96),
        )
        self.assertIn("water_clearance_too_small", result.reasons)

    def test_precomputed_water_distance_matches_exact_footprint_scan(self):
        terrain = flat_terrain(x0=-12, x1=12, z0=-12, z1=12)
        terrain[(6, 0)] = TerrainCell(6, 0, 63, "river", water=True)
        field = build_water_distance_field(terrain)

        direct = assess_footprint(
            0, 0, 9, 3, terrain,
            SiteRules(min_water_clearance=0, max_water_distance=96),
        )
        indexed = assess_footprint(
            0, 0, 9, 3, terrain,
            SiteRules(min_water_clearance=0, max_water_distance=96),
            water_distance_field=field,
        )

        self.assertIsNotNone(field)
        self.assertEqual(indexed.water_distance, direct.water_distance)
        self.assertEqual(indexed.water_distance, 2.0)

    def test_precomputed_water_distance_is_infinite_for_inland_window(self):
        terrain = {
            (x, z): TerrainCell(x, z, 64, "plains")
            for x in range(-4, 5) for z in range(-4, 5)
        }
        field = build_water_distance_field(terrain)

        result = assess_footprint(
            0, 0, 3, 3, terrain,
            water_distance_field=field,
        )

        self.assertIsNotNone(field)
        self.assertEqual(result.water_distance, float("inf"))

    def test_sparse_terrain_uses_legacy_water_scan_fallback(self):
        terrain = flat_terrain()
        del terrain[(8, 8)]

        self.assertIsNone(build_water_distance_field(terrain))
        direct = assess_footprint(0, 0, 3, 3, terrain)
        fallback = assess_footprint(
            0, 0, 3, 3, terrain,
            water_distance_field=build_water_distance_field(terrain),
        )
        self.assertEqual(fallback.water_distance, direct.water_distance)

    def test_distance_field_rejects_footprint_outside_its_window(self):
        small = {
            (x, z): TerrainCell(x, z, 64, "plains")
            for x in range(-1, 2) for z in range(-1, 2)
        }
        large = {
            (x, z): TerrainCell(x, z, 64, "plains")
            for x in range(-4, 5) for z in range(-4, 5)
        }
        field = build_water_distance_field(small)
        with self.assertRaisesRegex(ValueError, "does not cover"):
            assess_footprint(2, 0, 3, 3, large, water_distance_field=field)

    def test_distance_field_rejects_mismatched_terrain_coordinates(self):
        terrain = {(0, 0): TerrainCell(1, 0, 64, "plains")}
        with self.assertRaisesRegex(ValueError, "coordinates"):
            build_water_distance_field(terrain)

    def test_rejects_disallowed_biome_and_flood_risk(self):
        terrain = flat_terrain()
        terrain[(0, 0)] = TerrainCell(0, 0, 64, "swamp", flood_risk=True)
        result = assess_footprint(
            0, 0, 1, 1, terrain,
            SiteRules(allowed_biomes=("plains",), allow_flood_risk=False),
        )
        self.assertIn("biome_not_allowed", result.reasons)
        self.assertIn("flood_risk", result.reasons)




if __name__ == "__main__":
    unittest.main()
