import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from region_contract import REGION_IDS, REGION_SPECS, region_features_by_id

def feature(identifier, geometry_type="Polygon", ring=None):
    ring = ring or [[0,0],[10,0],[10,10],[0,0]]
    return {"type":"Feature","properties":{"id":identifier,"type":"natural_region"},
            "geometry":{"type":geometry_type,"coordinates":[ring]}}

def atlas(features):
    return {"type":"FeatureCollection","features":features}

class RegionContractTests(unittest.TestCase):
    def valid(self):
        return [feature(identifier) for identifier in REGION_IDS]

    def test_region_ids_are_derived_from_single_ordered_spec(self):
        self.assertEqual(REGION_IDS, tuple(spec[0] for spec in REGION_SPECS))

    def test_reordered_features_keep_stable_ids(self):
        result = region_features_by_id(atlas(list(reversed(self.valid()))))
        self.assertEqual(set(result), set(REGION_IDS))

    def test_duplicate_id_fails(self):
        with self.assertRaisesRegex(ValueError,"Duplicate natural region ID"):
            region_features_by_id(atlas(self.valid()+[feature(REGION_IDS[0])]))

    def test_missing_id_fails(self):
        with self.assertRaisesRegex(ValueError,"Missing natural region IDs"):
            region_features_by_id(atlas(self.valid()[:-1]))

    def test_unknown_id_fails(self):
        items=self.valid(); items[0]=feature("REG-UNKNOWN")
        with self.assertRaisesRegex(ValueError,"Unknown natural region ID"):
            region_features_by_id(atlas(items))

    def test_wrong_geometry_fails(self):
        items=self.valid(); items[0]=feature(REGION_IDS[0],"LineString")
        with self.assertRaisesRegex(ValueError,"geometry must be Polygon"):
            region_features_by_id(atlas(items))

    def test_unclosed_ring_fails(self):
        items=self.valid(); items[0]=feature(REGION_IDS[0],ring=[[0,0],[1,0],[1,1],[0,1]])
        with self.assertRaisesRegex(ValueError,"not closed"):
            region_features_by_id(atlas(items))

if __name__=="__main__":
    unittest.main()
