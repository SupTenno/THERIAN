#!/usr/bin/env python3
"""Regression tests for spatial-annotation source raster validation."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np

SCRIPT = Path(__file__).with_name("validate_spatial_annotations.py")
SPEC = importlib.util.spec_from_file_location("validate_spatial_annotations", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SourceLayerValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "layers.npz"

    def test_loads_expected_raster_shapes(self) -> None:
        shape = (MODULE.SIZE, MODULE.SIZE)
        np.savez(
            self.path,
            land=np.ones(shape, dtype=np.uint8),
            region_id=np.zeros(shape, dtype=np.int16),
        )

        land, region_id = MODULE.load_source_layers(self.path)

        self.assertEqual(shape, land.shape)
        self.assertEqual(shape, region_id.shape)
        self.assertTrue(land.all())

    def test_rejects_wrong_land_raster_shape(self) -> None:
        shape = (MODULE.SIZE, MODULE.SIZE)
        np.savez(
            self.path,
            land=np.ones((MODULE.SIZE - 1, MODULE.SIZE), dtype=np.uint8),
            region_id=np.zeros(shape, dtype=np.int16),
        )

        with self.assertRaisesRegex(ValueError, "land raster must have shape"):
            MODULE.load_source_layers(self.path)

    def test_rejects_wrong_region_raster_shape(self) -> None:
        shape = (MODULE.SIZE, MODULE.SIZE)
        np.savez(
            self.path,
            land=np.ones(shape, dtype=np.uint8),
            region_id=np.zeros((MODULE.SIZE, MODULE.SIZE - 1), dtype=np.int16),
        )

        with self.assertRaisesRegex(ValueError, "region_id raster must have shape"):
            MODULE.load_source_layers(self.path)

    def test_rejects_missing_required_array(self) -> None:
        np.savez(self.path, land=np.ones((MODULE.SIZE, MODULE.SIZE), dtype=np.uint8))

        with self.assertRaisesRegex(ValueError, "missing arrays"):
            MODULE.load_source_layers(self.path)

    def test_rejects_non_integer_region_indexes(self) -> None:
        shape = (MODULE.SIZE, MODULE.SIZE)
        np.savez(
            self.path,
            land=np.ones(shape, dtype=np.uint8),
            region_id=np.zeros(shape, dtype=np.float32),
        )

        with self.assertRaisesRegex(ValueError, "integer region indexes"):
            MODULE.load_source_layers(self.path)


    def test_rejects_non_binary_land_values(self) -> None:
        shape = (MODULE.SIZE, MODULE.SIZE)
        land = np.ones(shape, dtype=np.uint8)
        land[0, 0] = 2
        np.savez(self.path, land=land, region_id=np.zeros(shape, dtype=np.int16))

        with self.assertRaisesRegex(ValueError, "only binary values"):
            MODULE.load_source_layers(self.path)

    def test_rejects_out_of_range_region_on_land(self) -> None:
        shape = (MODULE.SIZE, MODULE.SIZE)
        region_id = np.zeros(shape, dtype=np.int16)
        region_id[0, 0] = len(MODULE.REGION_IDS)
        np.savez(self.path, land=np.ones(shape, dtype=np.uint8), region_id=region_id)

        with self.assertRaisesRegex(ValueError, "configured range 0..4"):
            MODULE.load_source_layers(self.path)

    def test_allows_out_of_range_region_index_outside_land(self) -> None:
        shape = (MODULE.SIZE, MODULE.SIZE)
        land = np.zeros(shape, dtype=np.uint8)
        region_id = np.full(shape, -1, dtype=np.int16)
        np.savez(self.path, land=land, region_id=region_id)

        loaded_land, loaded_regions = MODULE.load_source_layers(self.path)

        self.assertFalse(loaded_land.any())
        self.assertTrue(np.all(loaded_regions == -1))


class AnnotationDocumentStructureTests(unittest.TestCase):
    def test_accepts_minimal_well_formed_document(self) -> None:
        document = {"metadata": {"route_checks": []}, "features": []}

        self.assertIsNone(MODULE.validate_annotation_document(document))

    def test_rejects_non_object_root(self) -> None:
        self.assertIn("root must be a JSON object", MODULE.validate_annotation_document([]))

    def test_rejects_non_object_metadata(self) -> None:
        document = {"metadata": [], "features": []}

        self.assertIn("metadata must be a JSON object", MODULE.validate_annotation_document(document))

    def test_rejects_non_array_features(self) -> None:
        document = {"metadata": {}, "features": {}}

        self.assertIn("features must be an array", MODULE.validate_annotation_document(document))

    def test_rejects_malformed_feature_properties(self) -> None:
        document = {"metadata": {}, "features": [{"properties": []}]}

        self.assertIn("properties must be an object", MODULE.validate_annotation_document(document))

    def test_rejects_malformed_route_checks(self) -> None:
        document = {"metadata": {"route_checks": [None]}, "features": []}

        self.assertIn("route_checks must be an array of objects", MODULE.validate_annotation_document(document))


if __name__ == "__main__":
    unittest.main()
