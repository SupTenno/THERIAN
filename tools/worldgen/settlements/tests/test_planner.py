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
        self.assertEqual(result["schema_version"], 3)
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

    def test_plan_preserves_local_and_world_coordinates_with_source_fingerprint(self):
        origin_x, origin_z = 1200, -400
        local = flat_window()
        terrain = {
            (x + origin_x, z + origin_z): TerrainCell(
                x + origin_x, z + origin_z, cell.height, cell.biome,
                flood_status=cell.flood_status,
            )
            for (x, z), cell in local.items()
        }
        source = {
            "format": "therian-natural-layers-npz",
            "sha256": "a" * 64,
            "coordinate_contract_version": 1,
            "raster_coordinate_system": "LOCAL_XZ",
            "world_coordinate_system": "MINECRAFT_BLOCK_XZ",
            "origin_status": "local_generation_origin_only",
            "origin_x": origin_x, "origin_z": origin_z,
            "resolution": [141, 141],
            "requested_world_bounds": [origin_x - 70, origin_z - 70,
                                       origin_x + 71, origin_z + 71],
        }
        site = {
            "id": "test_village", "type": "hamlet",
            "center": {"x": origin_x, "z": origin_z}, "seed": 17,
            "building_count": 3, "radius": 40,
            "target_world_key": "continent_01",
        }
        result = plan_settlement(site, terrain, source_metadata=source)
        self.assertEqual(result["coordinate_contract_version"], 1)
        self.assertEqual(result["coordinate_system"], "LOCAL_XZ")
        self.assertEqual(result["center"], {"x": 0, "z": 0})
        self.assertEqual(result["center_world"], {"x": origin_x, "z": origin_z})
        self.assertEqual(result["target_world_key"], "continent_01")
        self.assertTrue(result["qa"]["source_fingerprint_present"])
        self.assertFalse(result["qa"]["runtime_placement_enabled"])
        self.assertTrue(result["placements"])
        for placement in result["placements"]:
            self.assertEqual(placement["world_x"], placement["x"] + origin_x)
            self.assertEqual(placement["world_z"], placement["z"] + origin_z)
        converted_rejections = [
            rejection for rejection in result["rejected_candidates"] if "world_x" in rejection
        ]
        self.assertTrue(converted_rejections)
        for rejection in converted_rejections:
            self.assertEqual(rejection["world_x"], rejection["x"] + origin_x)
            self.assertEqual(rejection["world_z"], rejection["z"] + origin_z)

    def test_rejects_wrong_coordinate_contract_version(self):
        source = {
            "sha256": "a" * 64, "coordinate_contract_version": 2,
            "raster_coordinate_system": "LOCAL_XZ",
            "world_coordinate_system": "MINECRAFT_BLOCK_XZ",
            "resolution": [141, 141], "origin_x": 0, "origin_z": 0,
        }
        site = {"id": "test", "type": "hamlet", "center": {"x": 0, "z": 0}}
        with self.assertRaisesRegex(ValueError, "unsupported terrain coordinate contract"):
            plan_settlement(site, flat_window(), source_metadata=source)

    def test_rejects_invalid_source_fingerprint(self):
        source = {
            "format": "therian-natural-layers-npz",
            "sha256": "not-a-sha", "coordinate_contract_version": 1,
            "raster_coordinate_system": "LOCAL_XZ",
            "world_coordinate_system": "MINECRAFT_BLOCK_XZ",
            "origin_status": "local_generation_origin_only",
            "origin_x": 0, "origin_z": 0, "resolution": [141, 141],
            "requested_world_bounds": [-70, -70, 71, 71],
        }
        site = {"id": "test", "type": "hamlet", "center": {"x": 0, "z": 0}}
        with self.assertRaisesRegex(ValueError, "lowercase SHA-256"):
            plan_settlement(site, flat_window(), source_metadata=source)

    def test_rejects_center_outside_source_window(self):
        source = {
            "format": "therian-natural-layers-npz",
            "sha256": "a" * 64, "coordinate_contract_version": 1,
            "raster_coordinate_system": "LOCAL_XZ",
            "world_coordinate_system": "MINECRAFT_BLOCK_XZ",
            "origin_status": "local_generation_origin_only",
            "origin_x": 0, "origin_z": 0, "resolution": [141, 141],
            "requested_world_bounds": [10, 10, 20, 20],
        }
        site = {"id": "test", "type": "hamlet", "center": {"x": 0, "z": 0}}
        with self.assertRaisesRegex(ValueError, "outside the requested terrain window"):
            plan_settlement(site, flat_window(), source_metadata=source)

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
