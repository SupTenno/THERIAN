import unittest

from tools.worldgen.settlements.site_selector import (
    SiteSelectionRules, evaluate_site_candidate, rank_site_candidates,
)
from tools.worldgen.settlements.site_evaluator import TerrainCell


def flat_terrain(size=81, height=70):
    half = size // 2
    return {
        (x, z): TerrainCell(x, z, height, "code:1")
        for x in range(-half, half + 1)
        for z in range(-half, half + 1)
    }


class SiteSelectorTests(unittest.TestCase):
    def test_ranks_complete_flat_site(self):
        terrain = flat_terrain()
        candidate = evaluate_site_candidate(
            (0, 0), terrain,
            SiteSelectionRules(radius=12, preferred_water_min=None, preferred_water_max=None),
        )
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate.min_height, 70)
        self.assertEqual(candidate.max_height, 70)
        self.assertEqual(candidate.buildable_ratio, 1.0)

    def test_rejects_incomplete_window(self):
        terrain = flat_terrain()
        del terrain[(0, 0)]
        candidate = evaluate_site_candidate(
            (0, 0), terrain, SiteSelectionRules(radius=12)
        )
        self.assertIsNone(candidate)

    def test_rejects_flood_risk_over_threshold(self):
        terrain = flat_terrain()
        for point, cell in list(terrain.items()):
            if point[0] ** 2 + point[1] ** 2 <= 12 ** 2:
                terrain[point] = TerrainCell(
                    cell.x, cell.z, cell.height, cell.biome, flood_risk=True
                )
        candidate = evaluate_site_candidate(
            (0, 0), terrain, SiteSelectionRules(radius=12, max_flood_risk_ratio=0.05)
        )
        self.assertIsNone(candidate)

    def test_rejects_steep_site(self):
        terrain = flat_terrain()
        for (x, z), cell in list(terrain.items()):
            terrain[(x, z)] = TerrainCell(x, z, cell.height + (x // 4), cell.biome)
        candidate = evaluate_site_candidate(
            (0, 0), terrain, SiteSelectionRules(radius=12, max_height_delta=3)
        )
        self.assertIsNone(candidate)

    def test_candidate_ranking_is_deterministic_and_spaced(self):
        terrain = flat_terrain(size=121)
        first = rank_site_candidates(
            (-60, -60, 61, 61), terrain,
            rules=SiteSelectionRules(radius=12, candidate_step=8,
                                     preferred_water_min=None, preferred_water_max=None),
            min_spacing=40, limit=4,
        )
        second = rank_site_candidates(
            (-60, -60, 61, 61), terrain,
            rules=SiteSelectionRules(radius=12, candidate_step=8,
                                     preferred_water_min=None, preferred_water_max=None),
            min_spacing=40, limit=4,
        )
        self.assertEqual(first, second)
        self.assertLessEqual(len(first), 4)
        for index, candidate in enumerate(first):
            for other in first[index + 1:]:
                self.assertGreaterEqual(
                    ((candidate.x - other.x) ** 2 + (candidate.z - other.z) ** 2) ** 0.5,
                    40,
                )


if __name__ == "__main__":
    unittest.main()
