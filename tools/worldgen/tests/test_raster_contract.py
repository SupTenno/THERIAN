import unittest

from tools.worldgen.raster_contract import (
    canonical_metadata,
    local_xz_to_cell,
    validate_metadata,
)


class RasterContractTests(unittest.TestCase):
    def test_canonical_metadata_matches_1200_grid(self):
        self.assertEqual([], validate_metadata(canonical_metadata(), (1200, 1200)))

    def test_shape_order_is_z_then_x(self):
        self.assertEqual([], validate_metadata(canonical_metadata(), (1200, 1200)))
        self.assertTrue(validate_metadata(canonical_metadata(), (1200, 1200, 3)))

    def test_missing_metadata_is_rejected(self):
        errors = validate_metadata({"grid_id": "LOCAL_XZ_1200"})
        self.assertIn("missing metadata field: width", errors)

    def test_wrong_axis_direction_is_rejected(self):
        metadata = canonical_metadata()
        metadata["row_axis"] = "-Z"
        self.assertIn("invalid metadata field: row_axis", validate_metadata(metadata))

    def test_wrong_grid_size_is_rejected(self):
        metadata = canonical_metadata()
        metadata["width"] = 1024
        self.assertIn("invalid metadata field: width", validate_metadata(metadata))

    def test_local_coordinates_map_to_column_row(self):
        self.assertEqual((12, 34), local_xz_to_cell(12, 34))

    def test_python_round_ties_to_even_are_explicit(self):
        self.assertEqual((2, 4), local_xz_to_cell(2.5, 3.5))

    def test_last_valid_cell_is_accepted(self):
        self.assertEqual((1199, 1199), local_xz_to_cell(1199, 1199))

    def test_coordinate_at_1200_is_outside_raster(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            local_xz_to_cell(1200, 600)

    def test_boolean_coordinate_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "finite number"):
            local_xz_to_cell(True, 2)

    def test_non_finite_coordinate_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "finite number"):
            local_xz_to_cell(float("nan"), 2)


if __name__ == "__main__":
    unittest.main()
