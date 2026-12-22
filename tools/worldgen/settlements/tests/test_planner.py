import unittest
from unittest.mock import patch

from tools.worldgen.settlements.planner import (
    _plaza_goals, _route_matches_contract, _route_to_public_square, plan_settlement, validate_site_bounds,
)
from tools.worldgen.settlements.road_router import RoadRoute, RoadRules, find_road_route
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
    def test_plaza_access_candidates_cover_multiple_sides_deterministically(self):
        first = _plaza_goals((0, 0), (24, 0))
        second = _plaza_goals((0, 0), (24, 0))
        self.assertEqual(first, second)
        self.assertEqual(len(first), 16)
        self.assertEqual(len(set(first)), len(first))
        self.assertEqual(_plaza_goals((0, 0), (24, 0), limit=1)[0], first[0])
        self.assertGreaterEqual(len({
            "north" if z == -9 else "south" if z == 9 else "west" if x == -9 else "east"
            for x, z in first[:4]
        }), 4)

    def test_router_contract_requires_exact_markers_for_wet_route_cells(self):
        terrain = flat_window()
        wet_cell = (20, -1)
        terrain[wet_cell] = TerrainCell(
            wet_cell[0], wet_cell[1], 65, "code:1",
            water=True, water_surface=70, buildable=False,
        )
        points = tuple((x, -1) for x in range(24, 8, -1))
        start, goal = points[0], points[-1]

        hidden_water = RoadRoute(points, (), 15.0)
        self.assertFalse(_route_matches_contract(
            hidden_water, start, goal, terrain, set(), RoadRules(allow_bridges=False),
        ))
        self.assertFalse(_route_matches_contract(
            hidden_water, start, goal, terrain, set(), RoadRules(allow_bridges=True),
        ))

        marked_water = RoadRoute(points, (wet_cell,), 19.0)
        self.assertTrue(_route_matches_contract(
            marked_water, start, goal, terrain, set(), RoadRules(allow_bridges=True),
        ))
        self.assertFalse(_route_matches_contract(
            marked_water, start, goal, terrain, set(), RoadRules(allow_bridges=False),
        ))

    def test_router_contract_rejects_bridge_markers_on_dry_cells(self):
        terrain = flat_window()
        points = tuple((x, -1) for x in range(24, 8, -1))
        route = RoadRoute(points, ((20, -1),), 15.0)
        self.assertFalse(_route_matches_contract(
            route, points[0], points[-1], terrain, set(), RoadRules(allow_bridges=True),
        ))

    def test_router_contract_rejects_unbuildable_dry_cells(self):
        terrain = flat_window()
        terrain[(20, -1)] = TerrainCell(20, -1, 70, "code:1", buildable=False)
        points = tuple((x, -1) for x in range(24, 8, -1))
        route = RoadRoute(points, (), 15.0)
        self.assertFalse(_route_matches_contract(
            route, points[0], points[-1], terrain, set(), RoadRules(allow_bridges=False),
        ))

    def test_router_contract_rejects_excessive_dry_road_grade(self):
        terrain = flat_window()
        terrain[(20, -1)] = TerrainCell(20, -1, 73, "code:1")
        points = tuple((x, -1) for x in range(24, 8, -1))
        route = RoadRoute(points, (), 15.0)
        self.assertFalse(_route_matches_contract(
            route, points[0], points[-1], terrain, set(),
            RoadRules(allow_bridges=False, max_adjacent_height_delta=1),
        ))

    def test_router_contract_rejects_bridge_run_above_configured_span(self):
        terrain = flat_window()
        wet_cells = ((20, -1), (19, -1))
        for x, z in wet_cells:
            terrain[(x, z)] = TerrainCell(
                x, z, 65, "code:1", water=True, water_surface=70, buildable=False,
            )
        points = tuple((x, -1) for x in range(24, 8, -1))
        route = RoadRoute(points, wet_cells, 17.0)
        self.assertFalse(_route_matches_contract(
            route, points[0], points[-1], terrain, set(),
            RoadRules(allow_bridges=True, max_bridge_span=1),
        ))

    def test_road_planner_tries_another_plaza_entry_when_nearest_is_unavailable(self):
        terrain = flat_window()
        start = (24, 0)
        center = (0, 0)
        goals = _plaza_goals(center, start)
        attempted = []
        observed_blocked = []

        def route_finder(route_start, goal, _terrain, *, blocked_cells, rules):
            attempted.append(goal)
            observed_blocked.append(set(blocked_cells))
            if len(attempted) == 1:
                return None
            return find_road_route(
                route_start, goal, _terrain, blocked_cells=blocked_cells, rules=rules,
            )

        with patch("tools.worldgen.settlements.planner.find_road_route", side_effect=route_finder):
            route, failure = _route_to_public_square(
                start, center, terrain,
                blocked_cells={(30, 30)}, rules=RoadRules(allow_bridges=False),
                site_radius=48,
            )

        self.assertEqual(attempted[:2], list(goals[:2]))
        self.assertIn((0, 0), observed_blocked[0])
        self.assertIn((1, 1), observed_blocked[0])
        self.assertIn((30, 30), observed_blocked[0])
        self.assertNotIn(goals[0], observed_blocked[0])
        self.assertNotIn(goals[1], observed_blocked[1])
        self.assertIsNotNone(route)
        self.assertEqual(route.points[0], start)
        self.assertEqual(route.points[-1], goals[1])
        self.assertTrue(all(
            max(abs(x), abs(z)) > 9
            for x, z in route.points[:-1]
        ))
        self.assertIsNone(failure)

    def test_road_planner_rejects_discontinuous_router_path_and_tries_next_entry(self):
        terrain = flat_window()
        start = (24, 0)
        center = (0, 0)
        goals = _plaza_goals(center, start)
        attempted = []

        def route_finder(route_start, goal, _terrain, *, blocked_cells, rules):
            attempted.append(goal)
            if len(attempted) == 1:
                return RoadRoute(
                    points=(route_start, (route_start[0] + 2, route_start[1]), goal),
                    bridge_cells=(), total_cost=1.0,
                )
            return find_road_route(
                route_start, goal, _terrain, blocked_cells=blocked_cells, rules=rules,
            )

        with patch("tools.worldgen.settlements.planner.find_road_route", side_effect=route_finder):
            route, failure = _route_to_public_square(
                start, center, terrain,
                blocked_cells=set(), rules=RoadRules(allow_bridges=False),
                site_radius=48,
            )

        self.assertEqual(attempted[:2], list(goals[:2]))
        self.assertIsNotNone(route)
        self.assertEqual(route.points[0], start)
        self.assertEqual(route.points[-1], goals[1])
        self.assertTrue(all(
            abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1
            for a, b in zip(route.points, route.points[1:])
        ))
        self.assertIsNone(failure)

    def test_road_planner_reports_unavailable_when_no_plaza_entry_is_reachable(self):
        with patch("tools.worldgen.settlements.planner.find_road_route", return_value=None):
            route, failure = _route_to_public_square(
                (24, 0), (0, 0), flat_window(),
                blocked_cells=set(), rules=RoadRules(allow_bridges=False),
                site_radius=48,
            )

        self.assertIsNone(route)
        self.assertEqual(failure, "road_route_unavailable")

    def test_default_runtime_road_rules_keep_bridges_disabled(self):
        terrain = flat_window()
        site = {
            "id": "runtime_bridge_policy", "type": "village",
            "center": {"x": 0, "z": 0}, "seed": 42,
            "building_count": 1, "radius": 48,
            "min_water_clearance": 2,
        }
        observed_rules = []

        def route_finder(start, goal, _terrain, *, blocked_cells, rules):
            observed_rules.append(rules)
            return find_road_route(
                start, goal, _terrain, blocked_cells=blocked_cells, rules=rules,
            )

        with patch("tools.worldgen.settlements.planner.find_road_route", side_effect=route_finder):
            result = plan_settlement(site, terrain)

        self.assertGreater(result["qa"]["placed"], 0)
        self.assertTrue(observed_rules)
        self.assertTrue(all(rule.allow_bridges is False for rule in observed_rules))

    def test_creates_non_overlapping_plan_on_complete_flat_terrain(self):
        terrain = flat_window()
        site = {
            "id": "test_village", "type": "village",
            "center": {"x": 0, "z": 0}, "seed": 42,
            "building_count": 5, "radius": 48,
            "min_water_clearance": 2,
        }
        result = plan_settlement(site, terrain)
        self.assertEqual(result["schema_version"], 3)
        self.assertEqual(result["site_radius"], 48)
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
            road_points = [tuple(point) for point in placement["road_connection"]]
            self.assertEqual(
                road_points[0],
                (placement["x"], placement["z"] - (placement["length"] - 1) // 2 - 1),
            )
            self.assertEqual(
                max(
                    abs(road_points[-1][0] - result["center"]["x"]),
                    abs(road_points[-1][1] - result["center"]["z"]),
                ),
                9,
            )
            self.assertEqual(len(road_points), len(set(road_points)))
            self.assertTrue(all(
                abs(current[0] - previous[0]) + abs(current[1] - previous[1]) == 1
                for previous, current in zip(road_points, road_points[1:])
            ))

    def test_rejects_partial_footprint_when_one_cell_is_missing(self):
        terrain = flat_window()
        del terrain[(0, 0)]
        assessment = assess_footprint(0, 0, 3, 3, terrain)
        self.assertFalse(assessment.accepted)
        self.assertIn("terrain_data_missing", assessment.reasons)
        self.assertEqual(assessment.checked_cells, 8)

    def test_planner_marks_empty_plan_qa_as_not_accepted(self):
        site = {
            "id": "test_village", "type": "village",
            "center": {"x": 0, "z": 0}, "seed": 42,
            "building_count": 3, "radius": 24,
        }
        result = plan_settlement(site, {})
        self.assertEqual(result["qa"]["placed"], 0)
        self.assertEqual(result["roads"]["connections"], 0)
        for check in (
            "all_footprints_inside_terrain",
            "all_footprints_inside_site_radius",
            "all_placements_non_overlapping",
            "roads_avoid_building_footprints",
            "all_roads_inside_site_radius",
        ):
            with self.subTest(check=check):
                self.assertFalse(result["qa"][check])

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
        with self.assertRaisesRegex(ValueError, r"bounds\[0\] must be an integer"):
            validate_site_bounds(site, (520.5, 520, 680, 680))

    def test_bounds_validation_rejects_boolean_coordinates(self):
        site = {
            "id": "boolean_bounds", "type": "village",
            "center": {"x": 600, "z": 600}, "radius": 48,
        }
        with self.assertRaisesRegex(ValueError, r"bounds\[0\] must be an integer"):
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

    def test_rejects_site_ids_outside_the_paper_runtime_contract(self):
        invalid_ids = (None, 7, "ABc", "../village", "ab", "x" * 81)
        for site_id in invalid_ids:
            with self.subTest(site_id=site_id):
                site = {
                    "id": site_id, "type": "village",
                    "center": {"x": 0, "z": 0}, "radius": 48,
                }
                with self.assertRaisesRegex(ValueError, "site.id must contain"):
                    plan_settlement(site, flat_window())

    def test_rejects_malformed_allowed_biomes_before_planning(self):
        invalid_values = ("code:1", ["code:1", 7], [""], ["  "], None)
        for allowed_biomes in invalid_values:
            with self.subTest(allowed_biomes=allowed_biomes):
                site = {
                    "id": "invalid_biomes", "type": "village",
                    "center": {"x": 0, "z": 0}, "radius": 48,
                    "allowed_biomes": allowed_biomes,
                }
                with self.assertRaisesRegex(ValueError, "allowed_biomes must be an array"):
                    plan_settlement(site, flat_window())

    def test_accepts_explicit_allowed_biome_list(self):
        site = {
            "id": "allowed_biomes", "type": "village",
            "center": {"x": 0, "z": 0}, "seed": 42,
            "building_count": 1, "radius": 48,
            "min_water_clearance": 2, "allowed_biomes": ["code:1"],
        }
        result = plan_settlement(site, flat_window())
        self.assertGreater(result["qa"]["placed"], 0)
        self.assertEqual(result["site_id"], "allowed_biomes")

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
