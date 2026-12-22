import unittest

from tools.worldgen.settlements.planner import (
    plan_settlement, select_site_center, validate_site_bounds,
)
from tools.worldgen.settlements.site_evaluator import (
    TerrainCell, assess_footprint,
)


def flat_window(size=141):
    half = size // 2
    return {
        (x, z): TerrainCell(x, z, 70, "code:1")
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
        self.assertTrue(result["qa"]["all_roads_inside_site_radius"])
        self.assertEqual(result["roads"]["connections"], result["qa"]["placed"])

    def test_planner_emits_only_flat_footprints_accepted_by_runtime(self):
        terrain = flat_window()
        site = {
            "id": "runtime_flat_village", "type": "village",
            "center": {"x": 0, "z": 0}, "seed": 42,
            "building_count": 5, "radius": 48,
            "min_water_clearance": 2,
        }
        result = plan_settlement(site, terrain)
        self.assertGreater(result["qa"]["placed"], 0)
        for placement in result["placements"]:
            self.assertEqual(
                placement["terrain"]["min_height"],
                placement["terrain"]["max_height"],
                placement["building_id"],
            )

    def test_planner_rejects_gently_sloped_footprints_runtime_cannot_place(self):
        terrain = {
            (x, z): TerrainCell(x, z, 70 + (x % 2), "code:1")
            for x in range(-70, 71)
            for z in range(-70, 71)
        }
        site = {
            "id": "runtime_sloped_village", "type": "village",
            "center": {"x": 0, "z": 0}, "seed": 42,
            "building_count": 3, "radius": 48,
            "min_water_clearance": 2,
        }
        result = plan_settlement(site, terrain)
        self.assertEqual(result["qa"]["placed"], 0)
        self.assertTrue(any(
            "height_variation_exceeded" in candidate.get("reasons", [])
            for candidate in result["rejected_candidates"]
        ))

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

    def test_requires_bounds_to_cover_site_and_water_halo(self):
        site = {
            "id": "test_village", "type": "village",
            "center": {"x": 600, "z": 600}, "radius": 48,
            "min_water_clearance": 5, "max_mill_water_distance": 24,
        }
        validate_site_bounds(site, (520, 520, 680, 680))
        with self.assertRaisesRegex(ValueError, "water-search halo"):
            validate_site_bounds(site, (550, 550, 650, 650))

    def test_bounds_validation_rejects_negative_water_distances(self):
        site = {
            "id": "invalid_water_site", "type": "village",
            "center": {"x": 0, "z": 0}, "radius": 24,
            "min_water_clearance": -1,
        }
        with self.assertRaisesRegex(ValueError, "water distances"):
            validate_site_bounds(site, (-40, -40, 41, 41))

    def test_bounds_validation_rejects_unknown_settlement_type(self):
        site = {
            "id": "invalid_site", "type": "unknown_type",
            "center": {"x": 0, "z": 0}, "radius": 24,
        }
        with self.assertRaisesRegex(ValueError, "unsupported settlement type: unknown_type"):
            validate_site_bounds(site, (-40, -40, 41, 41))


    def test_auto_center_is_deterministic_and_inside_full_site_halo(self):
        terrain = flat_window(size=201)
        site = {
            "id": "auto_village", "type": "village",
            "center": {"x": 0, "z": 0}, "radius": 32,
            "min_water_clearance": 4, "max_mill_water_distance": 24,
        }
        bounds = (-100, -100, 101, 101)
        first = select_site_center(site, bounds, terrain, selection_radius=12,
                                   candidate_step=8, min_spacing=32)
        second = select_site_center(site, bounds, terrain, selection_radius=12,
                                    candidate_step=8, min_spacing=32)
        self.assertEqual(first, second)
        self.assertGreaterEqual(first["x"] - site["radius"] - first["required_water_halo"], bounds[0])
        self.assertGreaterEqual(first["z"] - site["radius"] - first["required_water_halo"], bounds[1])
        self.assertLess(first["x"] + site["radius"] + first["required_water_halo"] + 1, bounds[2] + 1)
        self.assertLess(first["z"] + site["radius"] + first["required_water_halo"] + 1, bounds[3] + 1)

    def test_auto_center_result_runs_through_canonical_settlement_planner(self):
        terrain = flat_window(size=241)
        site = {
            "id": "auto_hamlet", "type": "hamlet",
            "center": {"x": 0, "z": 0}, "seed": 19,
            "building_count": 1, "radius": 32,
            "min_water_clearance": 4,
        }
        bounds = (-120, -120, 121, 121)
        selection = select_site_center(
            site, bounds, terrain, selection_radius=12,
            candidate_step=8, min_spacing=32,
        )
        site["center"] = {"x": selection["x"], "z": selection["z"]}
        validate_site_bounds(site, bounds)
        result = plan_settlement(site, terrain)
        self.assertEqual(result["center"], site["center"])
        self.assertEqual(result["qa"]["requested"], 1)
        self.assertTrue(result["qa"]["all_footprints_inside_terrain"])
        self.assertTrue(result["qa"]["all_footprints_inside_site_radius"])
        self.assertTrue(result["qa"]["all_placements_non_overlapping"])
        self.assertTrue(result["qa"]["roads_avoid_building_footprints"])
        self.assertTrue(result["qa"]["all_roads_inside_site_radius"])

    def test_auto_center_rejects_when_no_complete_candidate_window(self):
        terrain = flat_window(size=41)
        site = {
            "id": "too_large_village", "type": "village",
            "center": {"x": 0, "z": 0}, "radius": 32,
        }
        with self.assertRaisesRegex(ValueError, "no suitable automatic settlement center"):
            select_site_center(site, (-20, -20, 21, 21), terrain, selection_radius=8)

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
