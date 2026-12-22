"""Synthetic tests for cross-layer ID and approval-gate checks."""
import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "research"))
from validate_cross_layer_ids import audit, registry_entries

def feature(identifier, kind="city", status="proposed", **extra):
    return {"type":"Feature","properties":{"id":identifier,"type":kind,"status":status,**extra},"geometry":{"type":"Point","coordinates":[1,1]}}

class CrossLayerIdTests(unittest.TestCase):
    def test_registry_table_is_read(self):
        self.assertEqual({"SET-ADV":"Город"}, registry_entries("| ID | Объект |\n|---|---|\n| SET-ADV | Город |"))

    def test_missing_registry_id_is_reported_as_warning(self):
        result = audit([{"features":[feature("SET-ADV")]}], {"LAND-TRADE-TOWER":"Торговая башня"})
        self.assertTrue(any("no exact atlas match" in x for x in result["warnings"]))

    def test_duplicate_id_across_layers_is_error(self):
        a = {"features":[feature("SET-ADV")]}
        b = {"features":[feature("SET-ADV")]}
        result = audit([a,b], {})
        self.assertTrue(any("duplicate id" in x for x in result["errors"]))

    def test_approved_feature_requires_provenance(self):
        result = audit([{"features":[feature("SET-ADV",status="approved")]}], {})
        self.assertTrue(any("requires source and confidence" in x for x in result["errors"]))

    def test_candidate_layer_is_not_promoted(self):
        result = audit([{"features":[feature("SET-ADV",status="candidate_only")]}], {})
        self.assertFalse(result["errors"])
        self.assertEqual("candidate_only", feature("SET-ADV",status="candidate_only")["properties"]["status"])

    def test_absent_optional_layer_does_not_break_audit(self):
        result = audit([{"features":[feature("SET-ADV")]}], {}, [None])
        self.assertTrue(any("skipped" in x for x in result["warnings"]))

    def test_registry_and_atlas_type_mismatch_is_error(self):
        result = audit([{"features":[feature("SET-ADV",kind="landmark")]}], {"SET-ADV":"Город авантюристов"})
        self.assertTrue(any("registry type" in x for x in result["errors"]))

    def test_missing_feature_type_is_error(self):
        item = feature("SET-ADV")
        del item["properties"]["type"]
        result = audit([{"features":[item]}], {})
        self.assertTrue(any("missing feature type" in x for x in result["errors"]))

if __name__ == "__main__":
    unittest.main()
