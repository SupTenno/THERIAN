import unittest

from tools.worldgen.settlements.site_evaluator import (
    FloodStatus, SiteRules, TerrainCell, assess_footprint,
)


def flat_terrain(x0=-8, x1=8, z0=-8, z1=8):
    terrain = {
        (x, z): TerrainCell(x, z, 64, "plains", flood_status=FloodStatus.SCREENED)
        for x in range(x0, x1 + 1)
        for z in range(z0, z1 + 1)
    }
    terrain[(-6, 0)] = TerrainCell(
        -6, 0, 63, "river", water=True, flood_status=FloodStatus.SCREENED
    )
    return terrain


class SiteEvaluatorTests(unittest.TestCase):
    def test_accepts_flat_complete_screened_footprint(self):
        result = assess_footprint(0, 0, 5, 7, flat_terrain())
        self.assertTrue(result.accepted)
        self.assertEqual(result.checked_cells, 35)
        self.assertEqual(result.min_height, 64)
        self.assertEqual(result.max_height, 64)
        self.assertEqual(result.flood_status, FloodStatus.SCREENED)

    def test_rejects_unknown_flood_status_by_default(self):
        terrain = flat_terrain()
        terrain[(0, 0)] = TerrainCell(0, 0, 64, "plains")
        result = assess_footprint(0, 0, 1, 1, terrain)
        self.assertFalse(result.accepted)
        self.assertIn("flood_risk_unknown", result.reasons)
        self.assertEqual(result.flood_status, FloodStatus.UNKNOWN)

    def test_unknown_flood_status_requires_explicit_override(self):
        terrain = flat_terrain()
        terrain[(0, 0)] = TerrainCell(0, 0, 64, "plains")
        result = assess_footprint(
            0, 0, 1, 1, terrain, SiteRules(allow_unknown_flood_status=True)
        )
        self.assertTrue(result.accepted)
        self.assertEqual(result.flood_status, FloodStatus.UNKNOWN)

    def test_rejects_height_variation_anywhere_in_footprint(self):
        terrain = flat_terrain()
        terrain[(2, 0)] = TerrainCell(2, 0, 70, "plains", flood_status=FloodStatus.SCREENED)
        result = assess_footprint(0, 0, 5, 5, terrain)
        self.assertIn("height_variation_exceeded", result.reasons)

    def test_rejects_river_crossing_inside_footprint(self):
        terrain = flat_terrain()
        terrain[(0, 0)] = TerrainCell(0, 0, 64, "plains", river=True,
                                      flood_status=FloodStatus.SCREENED)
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
            (x, z): TerrainCell(x, z, 64, "plains", flood_status=FloodStatus.SCREENED)
            for x in range(-4, 5) for z in range(-4, 5)
        }
        result = assess_footprint(0, 0, 3, 3, terrain)
        self.assertTrue(result.accepted)
        self.assertEqual(result.water_distance, float("inf"))

    def test_optional_max_water_distance_is_enforced(self):
        terrain = {
            (x, z): TerrainCell(x, z, 64, "plains", flood_status=FloodStatus.SCREENED)
            for x in range(-4, 5) for z in range(-4, 5)
        }
        result = assess_footprint(
            0, 0, 3, 3, terrain, SiteRules(max_water_distance=20)
        )
        self.assertIn("water_too_far", result.reasons)

    def test_water_clearance_uses_nearest_footprint_edge(self):
        terrain = flat_terrain(x0=-12, x1=12, z0=-12, z1=12)
        terrain[(6, 0)] = TerrainCell(
            6, 0, 63, "river", water=True, flood_status=FloodStatus.SCREENED
        )
        result = assess_footprint(
            0, 0, 9, 3, terrain,
            SiteRules(min_water_clearance=4, max_water_distance=96),
        )
        self.assertIn("water_clearance_too_small", result.reasons)

    def test_rejects_disallowed_biome_and_known_flood_risk(self):
        terrain = flat_terrain()
        terrain[(0, 0)] = TerrainCell(
            0, 0, 64, "swamp", flood_status=FloodStatus.AT_RISK
        )
        result = assess_footprint(
            0, 0, 1, 1, terrain,
            SiteRules(allowed_biomes=("plains",), allow_flood_risk=False),
        )
        self.assertIn("biome_not_allowed", result.reasons)
        self.assertIn("flood_risk", result.reasons)


if __name__ == "__main__":
    unittest.main()
