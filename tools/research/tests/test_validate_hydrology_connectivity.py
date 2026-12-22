import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "research"))
from validate_hydrology_connectivity import analyze


def feature(fid, coordinates, status="proposed_algorithmic"):
    return {
        "type": "Feature",
        "properties": {"id": fid, "type": "river", "status": status},
        "geometry": {"type": "LineString", "coordinates": coordinates},
    }


def collection(*features):
    return {"type": "FeatureCollection", "features": list(features)}


class HydrologyConnectivityTests(unittest.TestCase):
    def test_shared_endpoint_creates_exact_junction(self):
        result = analyze(collection(
            feature("R1", [[10, 10], [20, 20]]),
            feature("R2", [[20, 20], [30, 30]]),
        ))
        self.assertEqual(1, result["summary"]["exact_junctions"])
        self.assertEqual(1, result["summary"]["components"])
        self.assertEqual(0, result["summary"]["isolated_lines"])

    def test_near_endpoint_does_not_create_junction(self):
        result = analyze(collection(
            feature("R1", [[10, 10], [20, 20]]),
            feature("R2", [[20, 21], [30, 30]]),
        ))
        self.assertEqual(0, result["summary"]["exact_junctions"])
        self.assertEqual(2, result["summary"]["components"])
        self.assertEqual(2, result["summary"]["near_endpoint_candidates"])

    def test_endpoint_touching_middle_of_other_line_is_candidate_only(self):
        result = analyze(collection(
            feature("R1", [[10, 10], [20, 20]]),
            feature("R2", [[15, 15], [15, 25]]),
        ))
        self.assertEqual(0, result["summary"]["exact_junctions"])
        self.assertGreaterEqual(result["summary"]["near_endpoint_candidates"], 1)

    def test_disconnected_lines_are_separate_components(self):
        result = analyze(collection(
            feature("R1", [[10, 10], [20, 20]]),
            feature("R2", [[100, 100], [110, 110]]),
        ))
        self.assertEqual(2, result["summary"]["components"])
        self.assertEqual(2, result["summary"]["isolated_lines"])

    def test_three_rivers_at_same_endpoint_form_degree_three_junction(self):
        result = analyze(collection(
            feature("R1", [[10, 10], [20, 20]]),
            feature("R2", [[20, 20], [30, 30]]),
            feature("R3", [[20, 20], [30, 10]]),
        ))
        self.assertEqual(1, result["summary"]["exact_junctions"])
        self.assertEqual(3, result["junctions"][0]["degree"])

    def test_duplicate_river_id_is_rejected(self):
        result = analyze(collection(
            feature("R1", [[10, 10], [20, 20]]),
            feature("R1", [[20, 20], [30, 30]]),
        ))
        self.assertTrue(any("duplicate river id" in error for error in result["errors"]))

    def test_zero_length_segment_is_rejected(self):
        result = analyze(collection(feature("R1", [[10, 10], [10, 10], [20, 20]])))
        self.assertTrue(any("zero-length" in error for error in result["errors"]))

    def test_invalid_near_tolerance_is_rejected(self):
        result = analyze(collection(feature("R1", [[10, 10], [20, 20]])), float("nan"))
        self.assertTrue(any("near_tolerance" in error for error in result["errors"]))

    def test_unapproved_layer_is_explicitly_draft(self):
        result = analyze(collection(feature("R1", [[10, 10], [20, 20]])))
        self.assertTrue(any("not approved" in warning for warning in result["warnings"]))


    def test_endpoint_touching_line_interior_is_not_exact_junction(self):
        result = analyze(collection(
            feature("R1", [[10, 10], [20, 20]]),
            feature("R2", [[15, 15], [15, 25]]),
        ))
        self.assertEqual(0, result["summary"]["exact_junctions"])
        self.assertTrue(any(
            item["river_id"] == "R2" and item["near_river_id"] == "R1"
            and item["distance"] == 0
            for item in result["near_endpoint_candidates"]
        ))

    def test_cycle_in_endpoint_graph_is_reported(self):
        result = analyze(collection(
            feature("R1", [[10, 10], [20, 20]]),
            feature("R2", [[20, 20], [30, 10]]),
            feature("R3", [[30, 10], [10, 10]]),
        ))
        self.assertEqual(1, result["summary"]["cycles"])

    def test_repository_hydrology_candidates_have_one_exact_junction(self):
        import json
        path = ROOT / "world" / "maps" / "hydrology-candidates-v0.1.geojson"
        with path.open(encoding="utf-8") as source:
            data = json.load(source)
        result = analyze(data)
        self.assertEqual([], result["errors"])
        self.assertEqual(7, result["summary"]["lines"])
        self.assertEqual(1, result["summary"]["exact_junctions"])
        self.assertEqual(6, result["summary"]["components"])
        self.assertEqual(5, result["summary"]["isolated_lines"])
        junction = result["junctions"][0]
        self.assertEqual([981.0, 589.0], junction["coordinate"])
        self.assertEqual(2, junction["degree"])
        self.assertEqual(3, result["summary"]["near_endpoint_candidates"])
        self.assertEqual(0, result["summary"]["cycles"])

if __name__ == "__main__":
    unittest.main()
