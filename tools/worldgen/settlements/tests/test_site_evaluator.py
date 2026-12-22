import unittest

from tools.worldgen.settlements.site_evaluator import (
    SiteRules, TerrainCell, assess_footprint, terrain_from_snapshot,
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

    def test_rejects_disallowed_biome_and_flood_risk(self):
        terrain = flat_terrain()
        terrain[(0, 0)] = TerrainCell(0, 0, 64, "swamp", flood_risk=True)
        result = assess_footprint(
            0, 0, 1, 1, terrain,
            SiteRules(allowed_biomes=("plains",), allow_flood_risk=False),
        )
        self.assertIn("biome_not_allowed", result.reasons)
        self.assertIn("flood_risk", result.reasons)

    def test_snapshot_adapter_rejects_duplicate_coordinates(self):
        snapshot = {
            "schema": "therian.terrain.snapshot.v1",
            "cells": [
                {"x": 0, "z": 0, "height": 64},
                {"x": 0, "z": 0, "height": 65},
            ],
        }
        with self.assertRaisesRegex(ValueError, "duplicate terrain coordinate"):
            terrain_from_snapshot(snapshot)


if __name__ == "__main__":
    unittest.main()
