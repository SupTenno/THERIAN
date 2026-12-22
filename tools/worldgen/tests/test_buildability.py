from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from buildability import SITE_SPECS, _footprint_metrics, _footprint_metrics_with_reasons, analyze_buildability


def sample_layers(size: int = 192) -> dict[str, np.ndarray]:
    z, x = np.mgrid[:size, :size]
    height = (
        22.0
        + 2.2 * np.sin(x / 17.0)
        + 2.0 * np.cos(z / 21.0)
        + 0.8 * np.sin((x + z) / 29.0)
    ).astype(np.float32)
    land = np.ones((size, size), dtype=bool)
    land[:5, :] = False
    land[-5:, :] = False
    land[:, :5] = False
    land[:, -5:] = False
    river = np.zeros_like(land)
    river[5:-5, 92:94] = True
    lake = np.zeros_like(land)
    lake[125:134, 125:134] = True
    return {
        "height": height,
        "land": land,
        "river_mask": river,
        "lake_mask": lake,
    }


class BuildabilityTests(unittest.TestCase):
    def test_analysis_is_deterministic_and_ids_are_stable(self) -> None:
        layers = sample_layers()
        first = analyze_buildability(layers, max_per_type=2)
        second = analyze_buildability(layers, max_per_type=2)
        self.assertEqual(first, second)
        ids = [feature["properties"]["id"] for feature in first["features"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_footprints_are_inside_raster_and_do_not_overlap_water(self) -> None:
        layers = sample_layers()
        result = analyze_buildability(layers, max_per_type=3)
        for feature in result["features"]:
            props = feature["properties"]
            x0, z0, x1, z1 = props["bounds_local_xz"]
            self.assertGreaterEqual(x0, 0)
            self.assertGreaterEqual(z0, 0)
            self.assertLessEqual(x1, layers["land"].shape[1])
            self.assertLessEqual(z1, layers["land"].shape[0])
            self.assertTrue(np.all(layers["land"][z0:z1, x0:x1]))
            self.assertFalse(np.any(
                (layers["river_mask"] | layers["lake_mask"])[z0:z1, x0:x1]
            ))
            self.assertEqual(feature["geometry"]["type"], "Polygon")

    def test_rejects_even_one_non_land_cell_inside_footprint(self) -> None:
        shape = (96, 96)
        height = np.full(shape, 20.0, dtype=np.float32)
        land = np.ones(shape, dtype=bool)
        land[48, 48] = False
        water = np.zeros(shape, dtype=bool)
        distance = np.full(shape, 10.0, dtype=np.float32)
        slope = np.zeros(shape, dtype=np.float32)
        spec = SITE_SPECS["village"]
        self.assertIsNone(_footprint_metrics(
            height, slope, land, water, distance, distance, spec, 48, 48
        ))

    def test_rejects_footprint_outside_raster_and_excessive_slope(self) -> None:
        shape = (96, 96)
        height = np.full(shape, 20.0, dtype=np.float32)
        land = np.ones(shape, dtype=bool)
        water = np.zeros(shape, dtype=bool)
        distance = np.full(shape, 10.0, dtype=np.float32)
        slope = np.zeros(shape, dtype=np.float32)
        spec = SITE_SPECS["village"]
        self.assertIsNone(_footprint_metrics(
            height, slope, land, water, distance, distance, spec, 0, 0
        ))
        slope[48, 48] = spec.max_slope + 0.01
        self.assertIsNone(_footprint_metrics(
            height, slope, land, water, distance, distance, spec, 48, 48
        ))

    def test_candidate_types_have_explicit_footprint_specs(self) -> None:
        expected = {
            "capital", "city", "town", "village", "fortress",
            "port", "farm", "outpost", "dungeon_entrance",
        }
        self.assertEqual(set(SITE_SPECS), expected)
        for spec in SITE_SPECS.values():
            self.assertGreater(spec.width, 0)
            self.assertGreater(spec.depth, 0)

    def test_cut_and_fill_estimates_are_nonnegative_and_repeatable(self) -> None:
        result = analyze_buildability(sample_layers(), max_per_type=2)
        self.assertTrue(result["features"])
        for feature in result["features"]:
            props = feature["properties"]
            self.assertGreaterEqual(props["estimated_cut_blocks3"], 0.0)
            self.assertGreaterEqual(props["estimated_fill_blocks3"], 0.0)
            self.assertAlmostEqual(
                props["estimated_total_earthworks_blocks3"],
                props["estimated_cut_blocks3"] + props["estimated_fill_blocks3"],
                places=2,
            )

    def test_world_coordinates_require_both_origin_components(self) -> None:
        with self.assertRaises(ValueError):
            analyze_buildability(sample_layers(), origin_x=100)
        local = analyze_buildability(sample_layers(), max_per_type=1)
        world = analyze_buildability(
            sample_layers(), origin_x=1000, origin_z=-200, max_per_type=1
        )
        self.assertIsNone(local["metadata"]["world_origin"])
        self.assertEqual(world["metadata"]["world_origin"], {"x": 1000, "z": -200})
        for feature in world["features"]:
            x, z = feature["properties"]["center_local_xz"]
            self.assertEqual(feature["properties"]["center_world_xz"], [1000 + x, -200 + z])

    def test_candidates_never_claim_approval_or_construction(self) -> None:
        result = analyze_buildability(sample_layers(), max_per_type=2)
        self.assertTrue(result["features"])
        self.assertEqual(result["metadata"]["status"], "planning_candidates_only")
        self.assertTrue(result["metadata"]["no_structures_generated"])
        self.assertTrue(result["metadata"]["no_terrain_modified"])
        for feature in result["features"]:
            props = feature["properties"]
            self.assertEqual(props["status"], "candidate_only")
            self.assertFalse(props["construction"])
            self.assertFalse(props["grading_approved"])

    def test_footprint_rejection_includes_specific_reason(self) -> None:
        shape = (96, 96)
        height = np.full(shape, 20.0, dtype=np.float32)
        land = np.ones(shape, dtype=bool)
        water = np.zeros(shape, dtype=bool)
        distance = np.full(shape, 10.0, dtype=np.float32)
        slope = np.zeros(shape, dtype=np.float32)
        spec = SITE_SPECS["village"]
        slope[48, 48] = spec.max_slope + 0.1
        metrics, reasons = _footprint_metrics_with_reasons(
            height, slope, land, water, distance, distance, spec, 48, 48
        )
        self.assertIsNone(metrics)
        self.assertIn("maximum_slope_exceeded", reasons)

    def test_rejection_reasons_and_search_limits_are_reported(self) -> None:
        result = analyze_buildability(sample_layers(), max_per_type=2)
        metadata = result["metadata"]
        self.assertEqual(set(metadata["rejected_candidate_reasons"]), set(SITE_SPECS))
        self.assertEqual(set(metadata["candidate_search_diagnostics"]), set(SITE_SPECS))
        self.assertTrue(any(
            reasons for reasons in metadata["rejected_candidate_reasons"].values()
        ))
        for diagnostic in metadata["candidate_search_diagnostics"].values():
            self.assertIn("candidate_limit", diagnostic)
            self.assertIn("stopped_at_candidate_limit", diagnostic)


if __name__ == "__main__":
    unittest.main()
