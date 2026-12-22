from __future__ import annotations

import copy
import unittest

from tools.worldgen.settlements.validate_settlement_plan import validate_plan


def valid_plan():
    return {
        "schema_version": 3,
        "plan_status": "candidate_only",
        "coordinate_contract_version": 1,
        "coordinate_system": "LOCAL_XZ",
        "source_terrain": {
            "format": "therian-natural-layers-npz",
            "sha256": "a" * 64,
            "coordinate_contract_version": 1,
            "raster_coordinate_system": "LOCAL_XZ",
            "world_coordinate_system": "MINECRAFT_BLOCK_XZ",
            "origin_status": "local_generation_origin_only",
            "origin_x": 100,
            "origin_z": -200,
            "resolution": [100, 100],
            "requested_world_bounds": [120, -180, 180, -120],
        },
        "target_world_key": "continent_01",
        "center": {"x": 40, "z": 40},
        "center_world": {"x": 140, "z": -160},
        "public_square": {"x": 40, "z": 40, "clear_radius": 9},
        "public_square_world": {"x": 140, "z": -160, "clear_radius": 9},
        "placements": [{
            "id": "house_01",
            "building_id": "house_rural_small_a",
            "x": 30, "z": 32, "world_x": 130, "world_z": -168,
            "width": 9, "length": 11,
            "terrain": {"flood_status": "screened"},
            "road_connection": [[30, 32], [31, 32]],
            "road_connection_world": [[130, -168], [131, -168]],
            "bridge_cells": [[31, 32]],
            "bridge_cells_world": [[131, -168]],
        }],
        "rejected_candidates": [{
            "x": 28, "z": 30, "world_x": 128, "world_z": -170,
            "reasons": ["footprint_outside_site_radius"],
        }],
        "roads": {"connections": 1},
        "flood_risk_assessment": {
            "status": "screened", "unknown_cells": 0,
            "at_risk_cells": 0, "screened_cells": 100,
        },
        "qa": {
            "placed": 1, "runtime_placement_enabled": False,
            "source_fingerprint_present": True,
            "requires_flood_review": False,
        },
    }


class SettlementPlanContractTests(unittest.TestCase):
    def test_accepts_valid_candidate_plan(self):
        self.assertEqual([], validate_plan(valid_plan()))

    def test_rejects_stale_source_fingerprint(self):
        errors = validate_plan(valid_plan(), expected_source_sha256="b" * 64)
        self.assertIn("source_terrain sha256 does not match the expected source file", errors)

    def test_rejects_wrong_target_world_key(self):
        errors = validate_plan(valid_plan(), expected_target_world_key="continent_02")
        self.assertIn("target_world_key does not match the expected target", errors)

    def test_rejects_public_square_origin_mismatch(self):
        plan = valid_plan()
        plan["public_square_world"]["z"] += 1
        self.assertIn("public_square_world does not match public_square plus source origin",
                      validate_plan(plan))

    def test_rejects_coordinate_origin_mismatch(self):
        plan = valid_plan()
        plan["placements"][0]["world_x"] += 1
        self.assertTrue(any("world coordinates do not match" in error
                            for error in validate_plan(plan)))

    def test_rejects_duplicate_placement_ids(self):
        plan = valid_plan()
        plan["placements"].append(copy.deepcopy(plan["placements"][0]))
        errors = validate_plan(plan)
        self.assertIn("duplicate placement id: house_01", errors)

    def test_rejects_unknown_flood_without_review_gate(self):
        plan = valid_plan()
        plan["flood_risk_assessment"]["unknown_cells"] = 12
        plan["qa"]["requires_flood_review"] = False
        self.assertIn("unknown or at-risk terrain must require flood review",
                      validate_plan(plan))

    def test_never_accepts_runtime_placement_enabled(self):
        plan = valid_plan()
        plan["qa"]["runtime_placement_enabled"] = True
        self.assertIn("runtime placement must remain disabled until Paper acceptance",
                      validate_plan(plan))

    def test_rejects_mismatched_route_coordinates(self):
        plan = valid_plan()
        plan["placements"][0]["road_connection_world"][1][0] += 1
        self.assertTrue(any("road_connection_world does not match" in error
                            for error in validate_plan(plan)))


if __name__ == "__main__":
    unittest.main()
