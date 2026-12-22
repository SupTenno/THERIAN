from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ci"))

from build_natural_layers import coastal_land_mask, drainage_accumulation, priority_flood, region_mask_metrics
from build_spatial_annotations import astar_land, sample_line, validate_spatial_inputs
from validate_spatial_annotations import validate_output_provenance, validate_route_completeness
from validate_surface_first_heightmap import validate as validate_surface_heightmap


class SurfaceHeightmapValidatorEdgeCaseTests(unittest.TestCase):
    def _write_inputs(self, directory, dtype, ring):
        import json
        from PIL import Image
        heightmap = Path(directory) / "height.png"
        outline = Path(directory) / "outline.json"
        Image.fromarray(np.zeros((1200, 1200), dtype=dtype)).save(heightmap)
        outline.write_text(json.dumps({"geometry": {"coordinates": [ring]}}), encoding="utf-8")
        return heightmap, outline

    def test_wrong_bit_depth_stops_before_terrain_statistics(self):
        import tempfile
        ring = [[100, 100], [1100, 100], [1100, 1100], [100, 1100], [100, 100]]
        with tempfile.TemporaryDirectory() as directory:
            heightmap, outline = self._write_inputs(directory, np.uint8, ring)
            errors = validate_surface_heightmap(heightmap, outline)
        self.assertEqual(len(errors), 1)
        self.assertIn("16-bit unsigned", errors[0])

    def test_empty_land_mask_returns_clear_error(self):
        import tempfile
        ring = [[1300, 1300], [1400, 1300], [1400, 1400], [1300, 1400], [1300, 1300]]
        with tempfile.TemporaryDirectory() as directory:
            heightmap, outline = self._write_inputs(directory, np.uint16, ring)
            errors = validate_surface_heightmap(heightmap, outline)
        self.assertEqual(errors, ["Outline rasterizes to an empty land mask"])

    def test_empty_ocean_mask_returns_clear_error(self):
        import tempfile
        ring = [[0, 0], [1199, 0], [1199, 1199], [0, 1199], [0, 0]]
        with tempfile.TemporaryDirectory() as directory:
            heightmap, outline = self._write_inputs(directory, np.uint16, ring)
            errors = validate_surface_heightmap(heightmap, outline)
        self.assertEqual(errors, ["Outline leaves no ocean pixels in 1200x1200 raster"])


class SpatialOutputProvenanceTests(unittest.TestCase):
    def test_current_snapshots_are_accepted(self):
        meta = {"source_heightmap_sha256":"h", "source_atlas_sha256":"a", "source_layers_sha256":"l"}
        layers = {"source_heightmap_sha256":"h", "source_atlas_sha256":"a"}
        self.assertEqual(validate_output_provenance(meta, "h", "a", "l", layers), [])

    def test_changed_heightmap_is_rejected(self):
        meta = {"source_heightmap_sha256":"old", "source_atlas_sha256":"a", "source_layers_sha256":"l"}
        layers = {"source_heightmap_sha256":"old", "source_atlas_sha256":"a"}
        self.assertTrue(validate_output_provenance(meta, "new", "a", "l", layers))

    def test_changed_atlas_is_rejected(self):
        meta = {"source_heightmap_sha256":"h", "source_atlas_sha256":"old", "source_layers_sha256":"l"}
        layers = {"source_heightmap_sha256":"h", "source_atlas_sha256":"old"}
        self.assertTrue(validate_output_provenance(meta, "h", "new", "l", layers))

    def test_changed_layers_archive_is_rejected(self):
        meta = {"source_heightmap_sha256":"h", "source_atlas_sha256":"a", "source_layers_sha256":"old"}
        layers = {"source_heightmap_sha256":"h", "source_atlas_sha256":"a"}
        self.assertTrue(validate_output_provenance(meta, "h", "a", "new", layers))

    def test_missing_provenance_is_rejected(self):
        self.assertEqual(len(validate_output_provenance({}, "h", "a", "l", {})), 5)


class SpatialInputValidationTests(unittest.TestCase):
    def valid_inputs(self):
        height = np.zeros((3, 3), dtype=np.uint16)
        land = np.ones((3, 3), dtype=bool)
        layers = {
            "land": land,
            "river_mask": np.zeros((3, 3), dtype=bool),
            "lake_mask": np.zeros((3, 3), dtype=bool),
            "region_id": np.zeros((3, 3), dtype=np.uint8),
        }
        return height, layers

    def test_valid_raster_inputs_are_converted_without_mask_coercion(self):
        height, layers = self.valid_inputs()
        result = validate_spatial_inputs(height, layers, size=3)
        self.assertEqual(result["height"].shape, (3, 3))
        self.assertEqual(result["land"].dtype, np.bool_)
        self.assertEqual(result["region_id"].dtype, np.uint8)

    def test_heightmap_must_be_uint16(self):
        height, layers = self.valid_inputs()
        with self.assertRaisesRegex(ValueError, "uint16"):
            validate_spatial_inputs(height.astype(np.uint8), layers, size=3)

    def test_required_layer_must_exist(self):
        height, layers = self.valid_inputs()
        del layers["lake_mask"]
        with self.assertRaisesRegex(ValueError, "missing arrays"):
            validate_spatial_inputs(height, layers, size=3)

    def test_layer_shape_must_match_heightmap(self):
        height, layers = self.valid_inputs()
        layers["river_mask"] = np.zeros((2, 2), dtype=bool)
        with self.assertRaisesRegex(ValueError, "shape 3x3"):
            validate_spatial_inputs(height, layers, size=3)

    def test_masks_must_be_boolean_not_silently_coerced(self):
        height, layers = self.valid_inputs()
        layers["land"] = np.ones((3, 3), dtype=np.uint8)
        with self.assertRaisesRegex(ValueError, "boolean dtype"):
            validate_spatial_inputs(height, layers, size=3)

    def test_unknown_region_code_fails(self):
        height, layers = self.valid_inputs()
        layers["region_id"][0, 0] = 5
        with self.assertRaisesRegex(ValueError, "unknown code"):
            validate_spatial_inputs(height, layers, size=3)

    def test_water_masks_must_be_inside_land(self):
        height, layers = self.valid_inputs()
        layers["land"][0, 0] = False
        layers["river_mask"][0, 0] = True
        with self.assertRaisesRegex(ValueError, "outside land"):
            validate_spatial_inputs(height, layers, size=3)


class HydrologyTests(unittest.TestCase):
    def test_coastal_mask_does_not_wrap_at_raster_edges(self) -> None:
        land = np.ones((5, 5), dtype=bool)
        land[:, 4] = False
        coast = coastal_land_mask(land)
        self.assertFalse(coast[2, 0])

    def test_priority_flood_visits_land_and_parents_precede_children(self) -> None:
        land = np.zeros((9, 9), dtype=bool)
        land[2:7, 2:7] = True
        elevation = np.full((9, 9), 10.0, dtype=np.float32)
        elevation[4, 4] = -5.0

        filled, parent, order = priority_flood(elevation, land)
        rank = np.full(land.shape, -1, dtype=np.int32)
        rank.flat[order] = np.arange(order.size, dtype=np.int32)
        children = np.flatnonzero(land & (parent >= 0))

        self.assertEqual(order.size, int(land.sum()))
        self.assertTrue(np.all(rank.flat[parent.flat[children]] < rank.flat[children]))
        self.assertTrue(np.all(filled[land] >= elevation[land]))



class RegionMaskMetricTests(unittest.TestCase):
    def test_overlap_uncovered_and_outside_land_are_counted(self):
        land = np.ones((3, 3), dtype=bool)
        first = np.zeros((3, 3), dtype=bool)
        second = np.zeros((3, 3), dtype=bool)
        first[0:2, 0:2] = True
        second[1:3, 1:3] = True
        land[2, 2] = False
        metrics = region_mask_metrics([first, second], land)
        self.assertEqual(metrics["overlap_land_cells"], 1)
        self.assertEqual(metrics["uncovered_land_cells"], 2)
        self.assertEqual(metrics["polygon_cells_outside_land"], 1)

    def test_region_masks_must_match_land_shape(self):
        with self.assertRaisesRegex(ValueError, "match the land raster shape"):
            region_mask_metrics([np.ones((2, 2), dtype=bool)], np.ones((3, 3), dtype=bool))

class PathfindingTests(unittest.TestCase):
    def test_line_sampling_never_exceeds_requested_step(self) -> None:
        points = sample_line([[0, 0], [15, 0]], step=8.0)
        distances = [
            np.hypot(second[0] - first[0], second[1] - first[1])
            for first, second in zip(points, points[1:])
        ]
        self.assertLessEqual(max(distances), 8.0)

    def test_astar_rejects_diagonal_corner_cutting(self) -> None:
        land = np.array([[True, False], [False, True]], dtype=bool)
        path = astar_land((0, 0), (1, 1), land, np.zeros((2, 2), dtype=np.float32))
        self.assertEqual(path, [])

    def test_astar_allows_clear_diagonal(self) -> None:
        land = np.ones((2, 2), dtype=bool)
        path = astar_land((0, 0), (1, 1), land, np.zeros((2, 2), dtype=np.float32))
        self.assertEqual(path, [[0, 0], [1, 1]])

    def test_astar_never_leaves_land(self) -> None:
        land = np.ones((7, 7), dtype=bool)
        land[2:5, 3] = False
        land[3, 3] = True
        slope = np.zeros((7, 7), dtype=np.float32)
        path = astar_land((0, 0), (6, 6), land, slope)
        self.assertTrue(path)
        for x, z in path:
            self.assertTrue(land[z, x])



class RouteCompletenessTests(unittest.TestCase):
    def test_missing_source_route_result_fails(self) -> None:
        errors = validate_route_completeness({"ROUTE-01": [[0, 0], [1, 0]]}, [], [])
        self.assertTrue(any("no A* result record" in error for error in errors))

    def test_failed_route_requires_reason_and_no_path(self) -> None:
        route_checks = [{"id": "ROUTE-01", "status": "failed", "failure_reason": None}]
        errors = validate_route_completeness({"ROUTE-01": [[0, 0], [1, 0]]}, route_checks, [])
        self.assertTrue(any("no failure reason" in error for error in errors))

    def test_required_route_failure_is_a_qa_error(self) -> None:
        route_checks = [{
            "id": "ROUTE-01", "status": "failed",
            "failure_reason": "no_contiguous_land_path_found",
        }]
        errors = validate_route_completeness(["ROUTE-01"], route_checks, [])
        self.assertTrue(any("could not be routed" in error for error in errors))

    def test_successful_route_requires_exactly_one_path(self) -> None:
        route_checks = [{"id": "ROUTE-01", "status": "success", "failure_reason": None}]
        path = {"type": "Feature", "properties": {
            "id": "ROUTE-01-REVISED-CANDIDATE",
            "annotation": "slope_aware_trade_route_option",
        }, "geometry": {"type": "LineString", "coordinates": [[0, 0], [1, 0]]}}
        self.assertEqual(validate_route_completeness({"ROUTE-01": [[0, 0], [1, 0]]}, route_checks, [path]), [])

    def test_derived_path_must_match_source_endpoints(self) -> None:
        route_checks = [{"id": "ROUTE-01", "status": "success", "failure_reason": None}]
        path = {"type": "Feature", "properties": {
            "id": "ROUTE-01-REVISED-CANDIDATE",
            "annotation": "slope_aware_trade_route_option",
        }, "geometry": {"type": "LineString", "coordinates": [[0, 0], [2, 0]]}}
        errors = validate_route_completeness(
            {"ROUTE-01": [[0, 0], [1, 0]]}, route_checks, [path]
        )
        self.assertTrue(any("endpoints do not match" in error for error in errors))

    def test_each_source_route_requires_its_own_derived_path(self) -> None:
        errors = validate_route_completeness(
            {"ROUTE-01": [[0, 0], [1, 0]], "ROUTE-02": [[0, 0], [1, 0]]},
            [
                {"id": "ROUTE-01", "status": "success", "failure_reason": None},
                {"id": "ROUTE-02", "status": "success", "failure_reason": None},
            ],
            [],
        )
        self.assertEqual(sum("exactly one derived path" in error for error in errors), 2)

    def test_duplicate_paths_for_one_route_fail(self) -> None:
        route_checks = [{"id": "ROUTE-01", "status": "success", "failure_reason": None}]
        path = {"type": "Feature", "properties": {
            "id": "ROUTE-01-REVISED-CANDIDATE",
            "annotation": "slope_aware_trade_route_option",
        }, "geometry": {"type": "LineString", "coordinates": [[0, 0], [1, 0]]}}
        errors = validate_route_completeness({"ROUTE-01": [[0, 0], [1, 0]]}, route_checks, [path, path])
        self.assertTrue(any("exactly one derived path" in error for error in errors))



    def test_ordered_region_features_follow_shared_region_ids(self):
        from build_spatial_annotations import ordered_region_features
        from region_contract import REGION_IDS
        features = {
            rid: {"properties": {"id": rid}}
            for rid in reversed(REGION_IDS)
        }
        ordered = ordered_region_features(features)
        self.assertEqual([feature["properties"]["id"] for feature in ordered], list(REGION_IDS))

class SpatialProvenanceTests(unittest.TestCase):
    def test_matching_heightmap_and_atlas_hashes_are_accepted(self):
        import tempfile
        from pathlib import Path
        from provenance import sha256_bytes
        from build_spatial_annotations import validate_spatial_provenance
        with tempfile.TemporaryDirectory() as directory:
            heightmap = Path(directory) / "height.png"
            atlas = Path(directory) / "atlas.json"
            heightmap.write_bytes(b"heightmap-v1")
            atlas.write_bytes(b"atlas-v1")
            layers = {
                "source_heightmap_sha256": np.asarray(sha256_bytes(heightmap.read_bytes())),
                "source_atlas_sha256": np.asarray(sha256_bytes(atlas.read_bytes())),
            }
            validate_spatial_provenance(layers, sha256_bytes(heightmap.read_bytes()), sha256_bytes(atlas.read_bytes()))

    def test_missing_provenance_requires_regeneration(self):
        from build_spatial_annotations import validate_spatial_provenance
        with self.assertRaisesRegex(ValueError, "regenerate natural layers"):
            validate_spatial_provenance({}, Path("height.png"), Path("atlas.json"))

    def test_changed_heightmap_is_rejected(self):
        import tempfile
        from pathlib import Path
        from provenance import sha256_bytes
        from build_spatial_annotations import validate_spatial_provenance
        with tempfile.TemporaryDirectory() as directory:
            heightmap = Path(directory) / "height.png"
            atlas = Path(directory) / "atlas.json"
            heightmap.write_bytes(b"heightmap-v1")
            atlas.write_bytes(b"atlas-v1")
            layers = {
                "source_heightmap_sha256": np.asarray(sha256_bytes(heightmap.read_bytes())),
                "source_atlas_sha256": np.asarray(sha256_bytes(atlas.read_bytes())),
            }
            heightmap.write_bytes(b"heightmap-v2")
            with self.assertRaisesRegex(ValueError, "source_heightmap_sha256"):
                validate_spatial_provenance(layers, sha256_bytes(heightmap.read_bytes()), sha256_bytes(atlas.read_bytes()))

    def test_changed_atlas_is_rejected(self):
        import tempfile
        from pathlib import Path
        from provenance import sha256_bytes
        from build_spatial_annotations import validate_spatial_provenance
        with tempfile.TemporaryDirectory() as directory:
            heightmap = Path(directory) / "height.png"
            atlas = Path(directory) / "atlas.json"
            heightmap.write_bytes(b"heightmap-v1")
            atlas.write_bytes(b"atlas-v1")
            layers = {
                "source_heightmap_sha256": np.asarray(sha256_bytes(heightmap.read_bytes())),
                "source_atlas_sha256": np.asarray(sha256_bytes(atlas.read_bytes())),
            }
            atlas.write_bytes(b"atlas-v2")
            with self.assertRaisesRegex(ValueError, "source_atlas_sha256"):
                validate_spatial_provenance(layers, sha256_bytes(heightmap.read_bytes()), sha256_bytes(atlas.read_bytes()))


class AtomicOutputTests(unittest.TestCase):
    def test_npz_writer_stores_river_centerline_array_not_file_handle(self):
        import tempfile
        from build_natural_layers import write_natural_layers_archive
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "layers.npz"
            centreline = np.array([[True, False], [False, True]], dtype=bool)
            write_natural_layers_archive(target, river_centerline=centreline)
            with np.load(target, allow_pickle=False) as archive:
                np.testing.assert_array_equal(archive["river_centerline"], centreline)
                self.assertEqual(archive["river_centerline"].dtype, np.bool_)

    def test_writer_failure_preserves_old_file_and_cleans_temp(self):
        import tempfile
        from atomic_output import atomic_write
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "result.bin"
            target.write_bytes(b"previous")
            def fail(stream):
                stream.write(b"partial")
                raise RuntimeError("interrupted")
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                atomic_write(target, fail)
            self.assertEqual(target.read_bytes(), b"previous")
            self.assertEqual([p.name for p in Path(directory).iterdir()], ["result.bin"])

    def test_replace_failure_preserves_old_file_and_cleans_temp(self):
        import tempfile
        from unittest.mock import patch
        from atomic_output import atomic_write
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "result.bin"
            target.write_bytes(b"previous")
            with patch("atomic_output.os.replace", side_effect=OSError("replace failed")):
                with self.assertRaisesRegex(OSError, "replace failed"):
                    atomic_write(target, lambda stream: stream.write(b"new"))
            self.assertEqual(target.read_bytes(), b"previous")
            self.assertEqual([p.name for p in Path(directory).iterdir()], ["result.bin"])


    def test_replacement_preserves_existing_file_permissions(self):
        import os
        import stat
        import tempfile
        from atomic_output import atomic_write_text
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "result.txt"
            target.write_text("old", encoding="utf-8")
            os.chmod(target, 0o640)
            atomic_write_text(target, "new")
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o640)

    def test_success_replaces_file(self):
        import tempfile
        from atomic_output import atomic_write_text
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "result.txt"
            target.write_text("old", encoding="utf-8")
            atomic_write_text(target, "complete")
            self.assertEqual(target.read_text(encoding="utf-8"), "complete")


class AdventurersQuarterValidatorRobustnessTests(unittest.TestCase):
    def test_non_object_root_returns_validation_error(self):
        from validate_adventurers_quarter import validate
        self.assertEqual(validate([]), ["quarter document root must be an object"])

    def test_missing_bounds_and_non_array_buildings_do_not_raise(self):
        from validate_adventurers_quarter import validate
        errors = validate({"quarter_bounds": None, "buildings": "not-an-array"})
        self.assertTrue(any("quarter_bounds: expected an object" in error for error in errors))
        self.assertTrue(any("buildings must be an array" in error for error in errors))

    def test_invalid_building_footprint_is_reported_without_crash(self):
        from validate_adventurers_quarter import validate
        data = {
            "quarter_bounds": {"x_min": 0, "z_min": 0, "x_max": 20, "z_max": 20},
            "buildings": [{"id": "broken", "footprint": {"x_min": 5, "z_min": 5, "x_max": "bad", "z_max": 10}}],
        }
        errors = validate(data)
        self.assertTrue(any("footprint: x_max must be a finite number" in error for error in errors))

    def test_malformed_route_waypoint_and_poi_are_reported_without_crash(self):
        from validate_adventurers_quarter import validate
        data = {
            "quarter_bounds": {"x_min": 0, "z_min": 0, "x_max": 20, "z_max": 20},
            "buildings": [{"id": "hall", "footprint": {"x_min": 2, "z_min": 2, "x_max": 5, "z_max": 5}}],
            "public_routes": [{"id": "bad-route", "clear_width": 3, "waypoints": [[1, 1], [float("nan"), 4]]}],
            "interaction_points": ["not-an-object"],
        }
        errors = validate(data)
        self.assertTrue(any("waypoint[1]" in error for error in errors))
        self.assertTrue(any("interaction_point[0]: expected an object" in error for error in errors))

    def test_boolean_and_non_finite_coordinates_are_rejected(self):
        from validate_adventurers_quarter import validate
        data = {
            "quarter_bounds": {"x_min": False, "z_min": 0, "x_max": 20, "z_max": 20},
            "buildings": [],
            "public_routes": [],
            "interaction_points": [],
        }
        errors = validate(data)
        self.assertTrue(any("x_min must be a finite number" in error for error in errors))


class WorldAtlasValidatorRobustnessTests(unittest.TestCase):
    def test_non_object_root_is_reported(self):
        from validate_world_atlas import validate
        errors, _ = validate([])
        self.assertEqual(errors, ["Root must be a JSON object"])

    def test_non_object_feature_and_properties_are_reported(self):
        from validate_world_atlas import validate
        errors, _ = validate({"type": "FeatureCollection", "features": ["bad", {
            "properties": [], "geometry": {"type": "Point", "coordinates": [1, 2]}
        }]})
        self.assertTrue(any("Feature 0: must be an object" in error for error in errors))
        self.assertTrue(any("properties must be an object" in error for error in errors))

    def test_boolean_and_non_finite_coordinates_are_not_accepted(self):
        from validate_world_atlas import validate
        errors, _ = validate({"type": "FeatureCollection", "features": [{
            "type": "Feature", "properties": {"id": "bad-point"},
            "geometry": {"type": "Point", "coordinates": [True, float("nan")]}
        }]})
        self.assertTrue(any("no valid finite coordinate pairs" in error for error in errors))

    def test_invalid_geometry_is_reported_instead_of_crashing(self):
        from validate_world_atlas import validate
        errors, _ = validate({"type": "FeatureCollection", "features": [{
            "type": "Feature", "properties": {"id": "broken"}, "geometry": None
        }]})
        self.assertTrue(any("broken: geometry must be an object" in error for error in errors))



class SpatialAnnotationCoordinateParsingTests(unittest.TestCase):
    def test_finite_coordinate_pair_is_rounded(self):
        from validate_spatial_annotations import rounded_xz
        self.assertEqual(rounded_xz([12.4, 27.6]), (12, 28))

    def test_boolean_and_non_finite_coordinates_are_rejected(self):
        from validate_spatial_annotations import rounded_xz
        self.assertIsNone(rounded_xz([True, 4]))
        self.assertIsNone(rounded_xz([float("nan"), 4]))
        self.assertIsNone(rounded_xz([4, float("inf")]))

    def test_malformed_coordinate_shapes_are_rejected(self):
        from validate_spatial_annotations import rounded_xz
        self.assertIsNone(rounded_xz(None))
        self.assertIsNone(rounded_xz([1]))
        self.assertIsNone(rounded_xz(["x", 2]))




class NaturalLayerThresholdValidationTests(unittest.TestCase):
    def test_positive_ordered_thresholds_are_accepted(self):
        from build_natural_layers import validate_thresholds
        validate_thresholds(2600, 18000)

    def test_zero_or_negative_river_threshold_is_rejected(self):
        from build_natural_layers import validate_thresholds
        for value in (0, -1):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "positive integer"):
                    validate_thresholds(value, 18000)

    def test_major_threshold_below_river_threshold_is_rejected(self):
        from build_natural_layers import validate_thresholds
        with self.assertRaisesRegex(ValueError, "greater than or equal"):
            validate_thresholds(2600, 2599)

    def test_boolean_thresholds_are_rejected(self):
        from build_natural_layers import validate_thresholds
        with self.assertRaises(ValueError):
            validate_thresholds(True, 18000)
        with self.assertRaises(ValueError):
            validate_thresholds(2600, False)




class PriorityFloodInputContractTests(unittest.TestCase):
    def test_shape_mismatch_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "identical shapes"):
            priority_flood(np.zeros((2, 3)), np.ones((3, 2), dtype=bool))

    def test_non_boolean_land_mask_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "boolean dtype"):
            priority_flood(np.zeros((2, 2)), np.ones((2, 2), dtype=np.uint8))

    def test_non_finite_elevation_is_rejected(self):
        elevation = np.zeros((2, 2), dtype=float)
        elevation[0, 0] = np.nan
        with self.assertRaisesRegex(ValueError, "finite numeric"):
            priority_flood(elevation, np.ones((2, 2), dtype=bool))

    def test_empty_and_all_water_rasters_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            priority_flood(np.empty((0, 0)), np.empty((0, 0), dtype=bool))
        with self.assertRaisesRegex(ValueError, "at least one land cell"):
            priority_flood(np.zeros((2, 2)), np.zeros((2, 2), dtype=bool))

    def test_non_array_inputs_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "two-dimensional NumPy array"):
            priority_flood([[1, 2], [3, 4]], np.ones((2, 2), dtype=bool))



class DrainageAccumulationContractTests(unittest.TestCase):
    def test_parent_shape_must_match_land_mask(self):
        with self.assertRaisesRegex(ValueError, "identical shapes"):
            drainage_accumulation(np.full((2, 2), -1), np.array([], dtype=np.int32), np.ones((2, 3), dtype=bool))

    def test_order_must_cover_each_land_cell_once(self):
        land = np.ones((2, 2), dtype=bool)
        parent = np.full((2, 2), -1, dtype=np.int32)
        with self.assertRaisesRegex(ValueError, "every land cell exactly once"):
            drainage_accumulation(parent, np.array([0, 1, 1, 3]), land)

    def test_parent_must_reference_land_or_outlet(self):
        land = np.array([[True, False]], dtype=bool)
        parent = np.array([[-1, 0]], dtype=np.int32)
        with self.assertRaisesRegex(ValueError, "reference land cells"):
            drainage_accumulation(parent, np.array([0]), land)

    def test_parent_must_precede_child(self):
        land = np.ones((1, 2), dtype=bool)
        parent = np.array([[1, -1]], dtype=np.int32)
        with self.assertRaisesRegex(ValueError, "precede children"):
            drainage_accumulation(parent, np.array([0, 1]), land)

    def test_valid_order_accumulates_upstream_cells(self):
        land = np.ones((1, 3), dtype=bool)
        parent = np.array([[-1, 0, 1]], dtype=np.int32)
        result = drainage_accumulation(parent, np.array([0, 1, 2]), land)
        np.testing.assert_array_equal(result, np.array([[3, 2, 1]], dtype=np.uint32))



if __name__ == "__main__":
    unittest.main()
