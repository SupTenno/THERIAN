"""Synthetic tests for THERIAN GeoJSON layer validation."""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "research"))
from validate_geojson_layer import validate_geojson  # noqa: E402


def valid_layer():
    return {
        "type": "FeatureCollection",
        "name": "synthetic fixture",
        "coordinate_system": "LOCAL_XZ_1200",
        "status": "draft",
        "features": [{
            "type": "Feature",
            "properties": {
                "id": "SET-TEST-01", "type": "settlement", "name": "Synthetic",
                "status": "approved", "source": "synthetic:test", "confidence": "high"
            },
            "geometry": {"type": "Point", "coordinates": [100, 200]}
        }]
    }


class GeoJSONLayerTests(unittest.TestCase):
    def test_valid_point_layer(self):
        errors, warnings = validate_geojson(valid_layer())
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

    def test_duplicate_ids_rejected(self):
        data = valid_layer()
        data["features"].append(copy.deepcopy(data["features"][0]))
        errors, _ = validate_geojson(data)
        self.assertTrue(any("duplicate ID" in e for e in errors))

    def test_proposed_without_provenance_is_warning_not_promotion(self):
        data = valid_layer()
        props = data["features"][0]["properties"]
        props["status"] = "proposed"
        del props["source"]
        del props["confidence"]
        errors, warnings = validate_geojson(data)
        self.assertEqual([], errors)
        self.assertTrue(any("provenance incomplete" in w for w in warnings))

    def test_approved_without_source_is_rejected(self):
        data = valid_layer()
        del data["features"][0]["properties"]["source"]
        errors, _ = validate_geojson(data)
        self.assertTrue(any("requires source" in e for e in errors))

    def test_coordinates_outside_local_grid_are_rejected(self):
        data = valid_layer()
        data["features"][0]["geometry"]["coordinates"] = [1201, 200]
        errors, _ = validate_geojson(data)
        self.assertTrue(any("outside LOCAL_XZ_1200" in e for e in errors))

    def test_boolean_coordinate_is_rejected(self):
        data = valid_layer()
        data["features"][0]["geometry"]["coordinates"] = [True, 200]
        errors, _ = validate_geojson(data)
        self.assertTrue(any("booleans are not coordinates" in e for e in errors))

    def test_polygon_ring_must_be_closed(self):
        data = valid_layer()
        data["features"][0]["geometry"] = {
            "type": "Polygon",
            "coordinates": [[[100, 100], [200, 100], [200, 200], [100, 200]]]
        }
        errors, _ = validate_geojson(data)
        self.assertTrue(any("not closed" in e for e in errors))

    def test_line_requires_two_points(self):
        data = valid_layer()
        data["features"][0]["geometry"] = {"type": "LineString", "coordinates": [[100, 100]]}
        errors, _ = validate_geojson(data)
        self.assertTrue(any("at least 2 positions" in e for e in errors))

    def test_document_cannot_claim_approved_with_proposed_features(self):
        data = valid_layer()
        data["status"] = "approved"
        data["features"][0]["properties"]["status"] = "proposed"
        errors, _ = validate_geojson(data)
        self.assertTrue(any("conflicts with feature" in e for e in errors))

    def test_coordinate_system_is_mandatory(self):
        data = valid_layer()
        del data["coordinate_system"]
        errors, _ = validate_geojson(data)
        self.assertTrue(any("coordinate system" in e for e in errors))

    def test_unknown_feature_status_is_rejected(self):
        data = valid_layer()
        data["features"][0]["properties"]["status"] = "finalized"
        errors, _ = validate_geojson(data)
        self.assertTrue(any("unknown status" in e for e in errors))


    def test_sparse_algorithmic_candidate_layer_remains_non_approved(self):
        data = valid_layer()
        data.pop("status")
        props = data["features"][0]["properties"]
        props.pop("type")
        props.pop("name")
        props["status"] = "proposed_algorithmic"
        props.pop("source")
        props.pop("confidence")
        errors, warnings = validate_geojson(data)
        self.assertEqual([], errors)
        self.assertGreaterEqual(len(warnings), 3)

    def test_approved_feature_requires_type_and_name(self):
        data = valid_layer()
        del data["features"][0]["properties"]["name"]
        errors, _ = validate_geojson(data)
        self.assertTrue(any("name: required for an accepted feature" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
