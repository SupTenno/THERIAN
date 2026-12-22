import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from region_contract import GRID_SIZE, REGION_IDS, REGION_SPECS, region_features_by_id


def feature(identifier, geometry_type="Polygon", ring=None, rings=None):
    ring = ring or [[0, 0], [10, 0], [10, 10], [0, 0]]
    coordinates = rings if rings is not None else [ring]
    return {
        "type": "Feature",
        "properties": {"id": identifier, "type": "natural_region"},
        "geometry": {"type": geometry_type, "coordinates": coordinates},
    }


def atlas(features):
    return {"type": "FeatureCollection", "features": features}


class RegionContractTests(unittest.TestCase):
    def valid(self):
        return [feature(identifier) for identifier in REGION_IDS]

    def test_region_ids_derive_from_single_ordered_spec(self):
        self.assertEqual(REGION_IDS, tuple(spec[0] for spec in REGION_SPECS))

    def test_reordered_features_keep_stable_ids(self):
        result = region_features_by_id(atlas(list(reversed(self.valid()))))
        self.assertEqual(set(result), set(REGION_IDS))

    def test_duplicate_id_fails(self):
        with self.assertRaisesRegex(ValueError, "Duplicate natural region ID"):
            region_features_by_id(atlas(self.valid() + [feature(REGION_IDS[0])]))

    def test_missing_id_fails(self):
        with self.assertRaisesRegex(ValueError, "Missing natural region IDs"):
            region_features_by_id(atlas(self.valid()[:-1]))

    def test_unknown_id_fails(self):
        items = self.valid()
        items[0] = feature("REG-UNKNOWN")
        with self.assertRaisesRegex(ValueError, "Unknown natural region ID"):
            region_features_by_id(atlas(items))

    def test_wrong_geometry_fails(self):
        items = self.valid()
        items[0] = feature(REGION_IDS[0], "LineString")
        with self.assertRaisesRegex(ValueError, "geometry must be Polygon"):
            region_features_by_id(atlas(items))

    def test_unclosed_ring_fails(self):
        items = self.valid()
        items[0] = feature(REGION_IDS[0], ring=[[0, 0], [1, 0], [1, 1], [0, 1]])
        with self.assertRaisesRegex(ValueError, "not closed"):
            region_features_by_id(atlas(items))

    def test_out_of_grid_coordinate_fails(self):
        items = self.valid()
        items[0] = feature(REGION_IDS[0], ring=[[0, 0], [GRID_SIZE, 0], [10, 10], [0, 0]])
        with self.assertRaisesRegex(ValueError, "outside the"):
            region_features_by_id(atlas(items))

    def test_non_numeric_coordinate_fails(self):
        items = self.valid()
        items[0] = feature(REGION_IDS[0], ring=[[0, 0], ["bad", 0], [10, 10], [0, 0]])
        with self.assertRaisesRegex(ValueError, "finite numbers"):
            region_features_by_id(atlas(items))

    def test_non_finite_coordinate_fails(self):
        items = self.valid()
        items[0] = feature(REGION_IDS[0], ring=[[0, 0], [float("nan"), 0], [10, 10], [0, 0]])
        with self.assertRaisesRegex(ValueError, "finite numbers"):
            region_features_by_id(atlas(items))

    def test_zero_area_ring_fails(self):
        items = self.valid()
        items[0] = feature(REGION_IDS[0], ring=[[0, 0], [5, 0], [10, 0], [0, 0]])
        with self.assertRaisesRegex(ValueError, "zero area"):
            region_features_by_id(atlas(items))

    def test_interior_rings_are_rejected_until_supported(self):
        outer = [[0, 0], [10, 0], [10, 10], [0, 0]]
        hole = [[2, 2], [3, 2], [3, 3], [2, 2]]
        items = self.valid()
        items[0] = feature(REGION_IDS[0], rings=[outer, hole])
        with self.assertRaisesRegex(ValueError, "exactly one exterior ring"):
            region_features_by_id(atlas(items))


if __name__ == "__main__":
    unittest.main()
