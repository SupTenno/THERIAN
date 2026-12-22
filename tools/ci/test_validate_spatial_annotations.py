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


if __name__ == "__main__":
    unittest.main()
