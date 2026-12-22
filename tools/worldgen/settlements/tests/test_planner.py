import unittest

from tools.worldgen.settlements.planner import plan_settlement
from tools.worldgen.settlements.site_evaluator import (
    FloodStatus, TerrainCell, assess_footprint,
)


def flat_window(size=141):
    half = size // 2
    return {
        (x, z): TerrainCell(x, z, 70, "code:1", flood_status=FloodStatus.SCREENED)
        for x in range(-half, half + 1)
        for z in range(-half, half + 1)
    }


class SettlementPlannerTests(unittest.TestCase):
    def test_creates_non_overlapping_plan_on_complete_flat_terrain(self):
        terrain = flat_window()
        site = {
            "id": "test_village", "type": "village",
            "center": {"x": 0, "z": 0}, "seed": 42,
            "building_count": 5, "radius": 48,
            "min_water_clearance": 2,
        }
        result = plan_settlement(site, terrain)
        self.assertGreater(result["qa"]["placed"], 0)
        self.assertLessEqual(result["qa"]["placed"], result["qa"]["requested"])
        self.assertTrue(result["qa"]["all_footprints_inside_terrain"])
        self.assertTrue(result["qa"]["all_footprints_inside_site_radius"])
        self.assertTrue(result["qa"]["all_placements_non_overlapping"])
        self.assertTrue(result["qa"]["roads_avoid_building_footprints"])
        self.assertEqual(result["roads"]["connections"], result["qa"]["placed"])
        self.assertEqual(result["schema_version"], 2)
        self.assertTrue(result["qa"]["all_placements_flood_screened"])
        self.assertFalse(result["qa"]["requires_flood_review"])

    def test_bundle_v1_unknown_flood_status_prevents_placement(self):
        terrain = {
            point: TerrainCell(cell.x, cell.z, cell.height, cell.biome)
            for point, cell in flat_window().items()
        }
        site = {
            "id": "test_village", "type": "hamlet",
            "center": {"x": 0, "z": 0}, "seed": 17,
            "building_count": 3, "radius": 24,
        }
        result = plan_settlement(site, terrain)
        self.assertEqual(result["qa"]["placed"], 0)
        self.assertTrue(result["qa"]["requires_flood_review"])
        self.assertGreater(result["flood_risk_assessment"]["unknown_cells"], 0)

    def test_explicit_unknown_flood_override_is_recorded(self):
        terrain = {
            point: TerrainCell(cell.x, cell.z, cell.height, cell.biome)
            for point, cell in flat_window().items()
        }
        site = {
            "id": "test_village", "type": "hamlet",
            "center": {"x": 0, "z": 0}, "seed": 17,
            "building_count": 3, "radius": 24,
            "allow_unknown_flood_status": True,
        }
        result = plan_settlement(site, terrain)
        self.assertTrue(result["flood_risk_assessment"]["unknown_policy_allows_placement"])
        self.assertTrue(result["qa"]["requires_flood_review"])

    def test_rejects_partial_footprint_when_one_cell_is_missing(self):
        terrain = flat_window()
        del terrain[(0, 0)]
        assessment = assess_footprint(0, 0, 3, 3, terrain)
        self.assertFalse(assessment.accepted)
        self.assertIn("terrain_data_missing", assessment.reasons)
        self.assertEqual(assessment.checked_cells, 8)

    def test_planner_places_nothing_when_terrain_is_missing(self):
        site = {
            "id": "test_village", "type": "village",
            "center": {"x": 0, "z": 0}, "seed": 42,
            "building_count": 3, "radius": 24,
        }
        result = plan_settlement(site, {})
        self.assertEqual(result["qa"]["placed"], 0)
        self.assertEqual(result["roads"]["connections"], 0)

    def test_is_deterministic(self):
        terrain = flat_window()
        site = {
            "id": "test_village", "type": "hamlet",
            "center": {"x": 0, "z": 0}, "seed": 17,
            "building_count": 3, "radius": 40,
        }
        self.assertEqual(plan_settlement(site, terrain), plan_settlement(site, terrain))


if __name__ == "__main__":
    unittest.main()
