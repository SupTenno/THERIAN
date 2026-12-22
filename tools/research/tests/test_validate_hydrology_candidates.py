import unittest

from tools.research.validate_hydrology_candidates import audit_hydrology_candidates


def feature(fid, kind, coords, status="proposed_algorithmic", confidence="low"):
    return {"type": "Feature", "properties": {"id": fid, "type": kind, "status": status,
            "confidence": confidence}, "geometry": {"type": "LineString", "coordinates": coords}}


def collections(candidates, atlas_features=()):
    return ({"type": "FeatureCollection", "crs": {"properties": {"name": "LOCAL_XZ_1200"}},
             "features": candidates},
            {"type": "FeatureCollection", "features": list(atlas_features)})


def square_outline():
    return {"geometry": {"type": "Polygon", "coordinates": [[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]]}}


class HydrologyCandidateTests(unittest.TestCase):
    def test_disjoint_candidate_is_clean(self):
        a, b = collections([feature("RIVER-CAND-01", "river_candidate", [[0, 0], [1, 1]])])
        report = audit_hydrology_candidates(a, b)
        self.assertEqual(0, report["summary"]["self_intersection_count"])
        self.assertEqual(0, report["summary"]["candidate_pair_relation_count"])

    def test_zero_length_segment_is_reported(self):
        a, b = collections([feature("RIVER-CAND-01", "river_candidate", [[0, 0], [0, 0]])])
        report = audit_hydrology_candidates(a, b)
        self.assertTrue(any("zero length" in item for item in report["candidates"][0]["errors"]))

    def test_self_crossing_is_reported(self):
        a, b = collections([feature("RIVER-CAND-01", "river_candidate",
                                     [[0, 0], [2, 2], [0, 2], [2, 0]])])
        report = audit_hydrology_candidates(a, b)
        self.assertTrue(report["candidates"][0]["self_intersections"])

    def test_pairwise_candidate_crossing_is_reported(self):
        first = feature("RIVER-CAND-01", "river_candidate", [[0, 1], [2, 1]])
        second = feature("RIVER-CAND-02", "river_candidate", [[1, 0], [1, 2]])
        a, b = collections([first, second])
        report = audit_hydrology_candidates(a, b)
        self.assertEqual(1, report["summary"]["candidate_pair_relation_count"])

    def test_shared_endpoint_is_reported_separately(self):
        first = feature("RIVER-CAND-01", "river_candidate", [[0, 0], [1, 1]])
        second = feature("RIVER-CAND-02", "river_candidate", [[1, 1], [2, 0]])
        a, b = collections([first, second])
        report = audit_hydrology_candidates(a, b)
        self.assertEqual(1, len(report["shared_endpoint_candidates"]))

    def test_intersection_with_existing_river_is_reported(self):
        candidate = feature("RIVER-CAND-01", "river_candidate", [[0, 1], [2, 1]])
        river = feature("RIVER-01", "river", [[1, 0], [1, 2]], status="proposed", confidence="medium")
        a, b = collections([candidate], [river])
        report = audit_hydrology_candidates(a, b)
        self.assertEqual(1, report["summary"]["candidate_atlas_river_relation_count"])

    def test_intersection_with_trade_route_is_reported(self):
        candidate = feature("RIVER-CAND-01", "river_candidate", [[0, 1], [2, 1]])
        route = feature("ROUTE-01", "trade_route", [[1, 0], [1, 2]], status="proposed", confidence="medium")
        a, b = collections([candidate], [route])
        report = audit_hydrology_candidates(a, b)
        self.assertEqual(1, report["summary"]["candidate_trade_route_relation_count"])

    def test_out_of_bounds_and_status_drift_are_reported(self):
        candidate = feature("RIVER-CAND-01", "river_candidate", [[-1, 0], [2, 1]], status="approved")
        a, b = collections([candidate])
        report = audit_hydrology_candidates(a, b)
        self.assertTrue(report["candidates"][0]["errors"])
        self.assertTrue(any("expected proposed_algorithmic" in item for item in report["warnings"]))

    def test_missing_root_metadata_is_warning_not_approval(self):
        a, b = collections([feature("RIVER-CAND-01", "river_candidate", [[0, 0], [1, 1]])])
        report = audit_hydrology_candidates(a, b)
        self.assertTrue(any("no root status" in item for item in report["warnings"]))
        self.assertEqual("proposed_algorithmic", report["candidates"][0]["status"])

    def test_coastline_audit_reports_inland_and_offshore_endpoints(self):
        candidate = feature("RIVER-CAND-01", "river_candidate", [[5, 5], [15, 5]])
        a, b = collections([candidate])
        report = audit_hydrology_candidates(a, b, square_outline())
        coast = report["candidates"][0]["coastline"]
        self.assertEqual(["inside", "outside"], [item["relation"] for item in coast["endpoints"]])
        self.assertEqual(1, len(coast["coastline_relations"]))
        self.assertEqual("proper", coast["coastline_relations"][0]["relation"])

    def test_candidate_without_coast_contact_is_reported_as_such(self):
        candidate = feature("RIVER-CAND-01", "river_candidate", [[2, 2], [8, 8]])
        a, b = collections([candidate])
        report = audit_hydrology_candidates(a, b, square_outline())
        self.assertEqual([], report["candidates"][0]["coastline"]["coastline_relations"])
        self.assertEqual(["inside", "inside"], [item["relation"] for item in report["candidates"][0]["coastline"]["endpoints"]])

    def test_invalid_open_coastline_ring_fails_clearly(self):
        candidate = feature("RIVER-CAND-01", "river_candidate", [[2, 2], [8, 8]])
        a, b = collections([candidate])
        invalid = {"geometry": {"type": "Polygon", "coordinates": [[[0, 0], [10, 0], [10, 10], [0, 10]]]}}
        with self.assertRaises(ValueError):
            audit_hydrology_candidates(a, b, invalid)


    def test_malformed_vertex_is_reported_without_crashing(self):
        candidate = feature("RIVER-CAND-01", "river_candidate", [[0, 0], 5, [1, 1]])
        a, b = collections([candidate])
        report = audit_hydrology_candidates(a, b)
        self.assertTrue(any("finite numeric coordinate pair" in item for item in report["candidates"][0]["errors"]))


if __name__ == "__main__":
    unittest.main()
