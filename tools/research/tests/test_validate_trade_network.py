"""Unit tests for the draft trade-network validator (synthetic data only)."""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "research"))
from validate_trade_network import validate_document  # noqa: E402


FIXTURES = ROOT / "tools" / "research" / "fixtures"


def valid_document():
    return json.loads((FIXTURES / "trade-network-valid.synthetic.json").read_text(encoding="utf-8"))


class TradeNetworkValidatorTests(unittest.TestCase):
    def test_valid_synthetic_graph_is_accepted(self):
        self.assertEqual([], validate_document(valid_document()))

    def test_invalid_fixture_is_rejected_for_unapproved_references(self):
        errors = validate_document(json.loads((FIXTURES / "trade-network-invalid.synthetic.json").read_text(encoding="utf-8")))
        joined = "\n".join(errors)
        self.assertIn("not approved", joined)
        self.assertIn("unknown to_node_id", joined)

    def test_active_edge_cannot_use_candidate_route(self):
        data = valid_document()
        data["routes"][0]["status"] = "candidate"
        self.assertTrue(any("active edge route" in e for e in validate_document(data)))

    def test_active_edge_cannot_use_draft_node(self):
        data = valid_document()
        data["nodes"][0]["status"] = "draft"
        self.assertTrue(any("active edge endpoint" in e for e in validate_document(data)))

    def test_duplicate_stable_id_is_rejected(self):
        data = valid_document()
        data["nodes"].append(copy.deepcopy(data["nodes"][0]))
        self.assertTrue(any("duplicate id" in e for e in validate_document(data)))

    def test_stable_ids_are_not_display_names(self):
        data = valid_document()
        data["nodes"][0]["id"] = "Северный город"
        self.assertTrue(any("invalid stable id format" in e for e in validate_document(data)))

    def test_out_of_bounds_local_coordinates_are_rejected(self):
        data = valid_document()
        data["nodes"][0]["local_position"]["x"] = 1201
        self.assertTrue(any("outside LOCAL_XZ_1200" in e for e in validate_document(data)))

    def test_boolean_is_not_accepted_as_coordinate(self):
        data = valid_document()
        data["nodes"][0]["local_position"]["x"] = True
        self.assertTrue(any("booleans are not coordinates" in e for e in validate_document(data)))

    def test_missing_provenance_is_rejected(self):
        data = valid_document()
        del data["nodes"][0]["source"]
        self.assertTrue(any("source.ref" in e for e in validate_document(data)))

    def test_invalid_edge_source_confidence_is_rejected(self):
        data = valid_document()
        data["edges"][0]["source"]["confidence"] = "certain"
        self.assertTrue(any("edge TRADE-TEST-01: source.ref" in e for e in validate_document(data)))

    def test_malformed_reference_type_does_not_crash(self):
        data = valid_document()
        data["edges"][0]["from_node_id"] = []
        data["edges"][0]["route_refs"] = [{}]
        errors = validate_document(data)
        self.assertTrue(any("from_node_id" in e for e in errors))
        self.assertTrue(any("route_refs" in e for e in errors))

    def test_validation_is_deterministic_for_stable_ids(self):
        data = valid_document()
        first = validate_document(data)
        second = validate_document(copy.deepcopy(data))
        self.assertEqual(first, second)
        self.assertEqual([], first)


if __name__ == "__main__":
    unittest.main()
