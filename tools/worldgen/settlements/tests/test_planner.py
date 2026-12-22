import unittest

from tools.worldgen.settlements.planner import plan_settlement, validate_site_bounds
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
        self.assertEqual(result["schema_version"], 2)
        self.assertGreater(result["qa"]["placed"], 0)
        self.assertLessEqual(result["qa"]["placed"], result["qa"]["requested"])
        self.assertTrue(result["qa"]["all_footprints_inside_terrain"])
        self.assertTrue(result["qa"]["all_footprints_inside_site_radius"])
        self.assertTrue(result["qa"]["all_placements_non_overlapping"])
        self.assertTrue(result["qa"]["roads_avoid_building_footprints"])
        self.assertTrue(result["qa"]["all_roads_inside_site_radius"])
        self.assertEqual(result["roads"]["connections"], result["qa"]["placed"])
        for placement in result["placements"]:
            self.assertEqual(placement["terrain"]["min_height"], placement["y"])
            self.assertEqual(placement["terrain"]["max_height"], placement["y"])
            self.assertEqual(len(placement["road_connection"]), len(placement["road_elevations"]))
            self.assertTrue(all(len(point) == 3 for point in placement["road_elevations"]))
            self.assertTrue(all(point[2] == 70 for point in placement["road_elevations"]))
            self.assertEqual(placement["bridge_cells"], [])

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

    def test_bounds_validation_rejects_fractional_coordinates(self):
        site = {
            "id": "fractional_bounds", "type": "village",
            "center": {"x": 600, "z": 600}, "radius": 48,
        }
        with self.assertRaisesRegex(ValueError, "bounds\\[0\\] must be an integer"):
            validate_site_bounds(site, (520.5, 520, 680, 680))

    def test_bounds_validation_rejects_boolean_coordinates(self):
        site = {
            "id": "boolean_bounds", "type": "village",
            "center": {"x": 600, "z": 600}, "radius": 48,
        }
        with self.assertRaisesRegex(ValueError, "bounds\\[0\\] must be an integer"):
            validate_site_bounds(site, (True, 520, 680, 680))

    def test_planner_rejects_fractional_center_coordinates(self):
        site = {
            "id": "fractional_center", "type": "village",
            "center": {"x": 600.75, "z": 600}, "radius": 48,
        }
        with self.assertRaisesRegex(ValueError, "center.x must be an integer"):
            plan_settlement(site, flat_window())

    def test_bounds_validation_rejects_string_center_coordinates(self):
        site = {
            "id": "string_center", "type": "village",
            "center": {"x": "600", "z": 600}, "radius": 48,
        }
        with self.assertRaisesRegex(ValueError, "center.x must be an integer"):
            validate_site_bounds(site, (520, 520, 680, 680))

    def test_rejects_fractional_boolean_and_string_planning_settings(self):
        invalid_settings = (
            ("radius", 48.5),
            ("building_count", True),
            ("seed", "17"),
            ("min_water_clearance", 2.5),
            ("max_adjacent_height_delta", False),
            ("max_mill_water_distance", 24.5),
            ("max_water_distance", 20.5),
            ("road_max_height_delta", 1.5),
        )
        for key, value in invalid_settings:
            with self.subTest(key=key, value=value):
                site = {
                    "id": "invalid_integer_setting", "type": "village",
                    "center": {"x": 0, "z": 0}, key: value,
                }
                with self.assertRaisesRegex(ValueError, rf"{key} must be an integer"):
                    plan_settlement(site, flat_window())

    def test_rejects_more_buildings_than_runtime_can_place(self):
        site = {
            "id": "too_many_buildings", "type": "village",
            "center": {"x": 0, "z": 0}, "building_count": 41,
            "radius": 48,
        }
        with self.assertRaisesRegex(ValueError, "building_count must be from 1 to 40"):
            plan_settlement(site, flat_window())

    def test_bounds_validation_rejects_fractional_site_radius(self):
        site = {
            "id": "fractional_radius", "type": "village",
            "center": {"x": 600, "z": 600}, "radius": 48.75,
        }
        with self.assertRaisesRegex(ValueError, "radius must be an integer"):
            validate_site_bounds(site, (520, 520, 680, 680))

    def test_rejects_non_object_site(self):
        with self.assertRaisesRegex(ValueError, "settlement site must be an object"):
            plan_settlement(None, flat_window())

    def test_bounds_validation_rejects_unknown_settlement_type(self):
        site = {
            "id": "invalid_site", "type": "unknown_type",
            "center": {"x": 0, "z": 0}, "radius": 24,
        }
        with self.assertRaisesRegex(ValueError, "unsupported settlement type: unknown_type"):
            validate_site_bounds(site, (-40, -40, 41, 41))

    def test_rejects_road_grade_above_paper_runtime_limit(self):
        site = {
            "id": "invalid_road_grade", "type": "village",
            "center": {"x": 0, "z": 0}, "seed": 17,
            "building_count": 3, "radius": 40,
            "road_max_height_delta": 2,
        }
        with self.assertRaisesRegex(ValueError, "road_max_height_delta must be 0 or 1"):
            plan_settlement(site, flat_window())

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
