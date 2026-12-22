import unittest

from tools.worldgen.settlements.bridge_planner import (
    BridgeRules, build_road_profile,
)
from tools.worldgen.settlements.road_router import RoadRoute
from tools.worldgen.settlements.site_evaluator import TerrainCell


class BridgePlannerTests(unittest.TestCase):
    def test_builds_flat_road_profile(self):
        terrain = {
            (x, 0): TerrainCell(x, 0, 64, "plains")
            for x in range(5)
        }
        profile = build_road_profile(
            RoadRoute(tuple((x, 0) for x in range(5)), (), 4.0), terrain
        )
        self.assertIsNotNone(profile)
        self.assertEqual([point.y for point in profile.points], [65] * 5)
        self.assertEqual(profile.bridges, ())

    def test_derives_bridge_deck_from_water_surface_and_bank_height(self):
        terrain = {
            (0, 0): TerrainCell(0, 0, 64, "bank"),
            (1, 0): TerrainCell(1, 0, 58, "river", water=True, river=True,
                                buildable=False, water_surface_height=63),
            (2, 0): TerrainCell(2, 0, 58, "river", water=True, river=True,
                                buildable=False, water_surface_height=63),
            (3, 0): TerrainCell(3, 0, 64, "bank"),
        }
        route = RoadRoute(tuple((x, 0) for x in range(4)), ((1, 0), (2, 0)), 8.0)
        profile = build_road_profile(route, terrain)
        self.assertIsNotNone(profile)
        self.assertEqual([point.y for point in profile.points], [65, 65, 65, 65])
        self.assertEqual(len(profile.bridges), 1)
        self.assertEqual(profile.bridges[0].deck_y, 65)
        self.assertEqual(profile.bridges[0].support_points[0][2], 59)

    def test_rejects_bridge_without_water_surface_elevation(self):
        terrain = {
            (0, 0): TerrainCell(0, 0, 64, "bank"),
            (1, 0): TerrainCell(1, 0, 58, "river", water=True, river=True, buildable=False),
            (2, 0): TerrainCell(2, 0, 64, "bank"),
        }
        route = RoadRoute(tuple((x, 0) for x in range(3)), ((1, 0),), 5.0)
        self.assertIsNone(build_road_profile(route, terrain))

    def test_rejects_bridge_with_unsafe_bank_ramp(self):
        terrain = {
            (0, 0): TerrainCell(0, 0, 64, "bank"),
            (1, 0): TerrainCell(1, 0, 60, "river", water=True, river=True,
                                buildable=False, water_surface_height=63),
            (2, 0): TerrainCell(2, 0, 68, "bank"),
        }
        route = RoadRoute(tuple((x, 0) for x in range(3)), ((1, 0),), 5.0)
        self.assertIsNone(build_road_profile(route, terrain))

    def test_rejects_water_at_route_endpoint(self):
        terrain = {
            (0, 0): TerrainCell(0, 0, 64, "bank"),
            (1, 0): TerrainCell(1, 0, 63, "water", water=True, buildable=False,
                                water_surface_height=63),
        }
        route = RoadRoute(tuple((x, 0) for x in range(2)), ((1, 0),), 2.0)
        self.assertIsNone(build_road_profile(route, terrain))


if __name__ == "__main__":
    unittest.main()
