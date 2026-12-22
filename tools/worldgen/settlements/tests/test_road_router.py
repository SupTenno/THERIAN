import unittest

from tools.worldgen.settlements.road_router import RoadRules, find_road_route
from tools.worldgen.settlements.site_evaluator import TerrainCell


def grid(width=9, depth=5):
    return {
        (x, z): TerrainCell(x, z, 64, "plains")
        for x in range(width)
        for z in range(depth)
    }


class RoadRouterTests(unittest.TestCase):
    def test_routes_over_flat_land(self):
        terrain = grid()
        route = find_road_route((0, 2), (8, 2), terrain)
        self.assertIsNotNone(route)
        self.assertEqual(route.points[0], (0, 2))
        self.assertEqual(route.points[-1], (8, 2))
        self.assertEqual(route.bridge_cells, ())

    def test_avoids_building_footprint(self):
        terrain = grid()
        blocked = {(x, 2) for x in range(3, 6)}
        route = find_road_route((0, 2), (8, 2), terrain, blocked_cells=blocked)
        self.assertIsNotNone(route)
        self.assertTrue(all(point not in blocked for point in route.points))

    def test_marks_short_river_crossing_as_bridge(self):
        terrain = grid()
        for x in (3, 4):
            terrain[(x, 2)] = TerrainCell(x, 2, 64, "river", river=True)
        blocked = {(x, z) for x in range(9) for z in (0, 1, 3, 4)}
        route = find_road_route(
            (0, 2), (8, 2), terrain, blocked_cells=blocked,
            rules=RoadRules(max_bridge_span=2),
        )
        self.assertIsNotNone(route)
        self.assertEqual(set(route.bridge_cells), {(3, 2), (4, 2)})

    def test_bridge_crossing_does_not_treat_riverbed_as_road_grade(self):
        terrain = grid()
        for x in (3, 4):
            terrain[(x, 2)] = TerrainCell(x, 2, 48, "river", water=True, river=True)
        blocked = {(x, z) for x in range(9) for z in (0, 1, 3, 4)}
        route = find_road_route(
            (0, 2), (8, 2), terrain, blocked_cells=blocked,
            rules=RoadRules(max_adjacent_height_delta=2, max_bridge_span=2),
        )
        self.assertIsNotNone(route)
        self.assertEqual(set(route.bridge_cells), {(3, 2), (4, 2)})

    def test_rejects_river_crossing_when_bridges_are_disabled(self):
        terrain = grid()
        for x in (3, 4):
            terrain[(x, 2)] = TerrainCell(x, 2, 64, "river", water=True, river=True)
        blocked = {(x, z) for x in range(9) for z in (0, 1, 3, 4)}
        route = find_road_route(
            (0, 2), (8, 2), terrain, blocked_cells=blocked,
            rules=RoadRules(allow_bridges=False),
        )
        self.assertIsNone(route)

    def test_rejects_crossing_longer_than_bridge_limit(self):
        terrain = grid()
        for x in (2, 3, 4, 5):
            terrain[(x, 2)] = TerrainCell(x, 2, 64, "river", river=True)
        blocked = {(x, z) for x in range(9) for z in (0, 1, 3, 4)}
        route = find_road_route(
            (0, 2), (8, 2), terrain, blocked_cells=blocked,
            rules=RoadRules(max_bridge_span=2),
        )
        self.assertIsNone(route)

    def test_rejects_unknown_terrain_instead_of_extrapolating(self):
        terrain = grid()
        del terrain[(4, 2)]
        route = find_road_route((0, 2), (8, 2), terrain)
        self.assertIsNotNone(route)
        self.assertNotIn((4, 2), route.points)

    def test_rejects_water_endpoint(self):
        terrain = grid()
        terrain[(8, 2)] = TerrainCell(8, 2, 63, "river", water=True, buildable=False)
        self.assertIsNone(find_road_route((0, 2), (8, 2), terrain))

    def test_does_not_cross_unbuildable_dry_cell(self):
        terrain = grid()
        terrain[(4, 2)] = TerrainCell(4, 2, 64, "cliff", buildable=False)
        route = find_road_route((0, 2), (8, 2), terrain)
        self.assertIsNotNone(route)
        self.assertNotIn((4, 2), route.points)

    def test_rejects_negative_or_non_finite_route_costs(self):
        terrain = grid()
        with self.assertRaisesRegex(ValueError, "road costs"):
            find_road_route((0, 2), (8, 2), terrain,
                            rules=RoadRules(water_cell_cost=-1.0))
        with self.assertRaisesRegex(ValueError, "road costs"):
            find_road_route((0, 2), (8, 2), terrain,
                            rules=RoadRules(slope_cost_per_block=float("inf")))

    def test_rejects_steep_height_step(self):
        terrain = grid()
        terrain[(4, 1)] = TerrainCell(4, 1, 80, "plains")
        terrain[(4, 2)] = TerrainCell(4, 2, 80, "plains")
        terrain[(4, 3)] = TerrainCell(4, 3, 80, "plains")
        route = find_road_route(
            (0, 2), (8, 2), terrain,
            rules=RoadRules(max_adjacent_height_delta=2),
        )
        self.assertIsNotNone(route)
        self.assertFalse(any(point in {(4, 1), (4, 2), (4, 3)} for point in route.points))


if __name__ == "__main__":
    unittest.main()
