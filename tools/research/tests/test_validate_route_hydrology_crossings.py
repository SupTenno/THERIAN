import unittest

from tools.research.validate_route_hydrology_crossings import analyze


def feature(identifier, kind, geometry, status="proposed"):
    return {"type":"Feature","properties":{"id":identifier,"type":kind,"status":status},"geometry":geometry}


def payload(route_segments, atlas_features, tolerance=8):
    return {
        "route_segments": route_segments,
        "atlas": {"type":"FeatureCollection","features":atlas_features},
        "bridge_candidate_tolerance": tolerance,
    }


class RouteHydrologyCrossingTests(unittest.TestCase):
    def test_route_river_crossing_is_reported(self):
        data = payload(
            [{"id":"SEG-1","coordinates":[[10,10],[30,30]]}],
            [feature("RIVER-1","river",{"type":"LineString","coordinates":[[10,30],[30,10]]})],
        )
        result = analyze(data)
        self.assertEqual(1,result["summary"]["crossing_count"])
        self.assertEqual([20.0,20.0],result["crossings"][0]["intersection"])

    def test_nearby_bridge_is_candidate_not_approved_aid(self):
        data = payload(
            [{"id":"SEG-1","coordinates":[[10,10],[30,30]]}],
            [
                feature("RIVER-1","river",{"type":"LineString","coordinates":[[10,30],[30,10]]}),
                feature("BRIDGE-1","bridge",{"type":"Point","coordinates":[21,20]}),
            ],
        )
        result = analyze(data)
        crossing = result["crossings"][0]
        self.assertEqual("BRIDGE-1",crossing["nearby_bridge_candidates"][0]["id"])
        self.assertFalse(crossing["approved_bridge_candidate_nearby"])

    def test_approved_bridge_candidate_is_reported_but_not_travel_proof(self):
        data = payload(
            [{"id":"SEG-1","coordinates":[[10,10],[30,30]]}],
            [
                feature("RIVER-1","river",{"type":"LineString","coordinates":[[10,30],[30,10]]}),
                feature("BRIDGE-1","bridge",{"type":"Point","coordinates":[20,20]},"approved"),
            ],
        )
        result = analyze(data)
        self.assertTrue(result["crossings"][0]["approved_bridge_candidate_nearby"])

    def test_collinear_overlap_is_detected(self):
        data = payload(
            [{"id":"SEG-1","coordinates":[[10,10],[30,10]]}],
            [feature("RIVER-1","river",{"type":"LineString","coordinates":[[20,10],[40,10]]})],
        )
        result = analyze(data)
        self.assertEqual(1,result["summary"]["crossing_count"])

    def test_invalid_route_coordinate_is_rejected(self):
        data = payload(
            [{"id":"SEG-1","coordinates":[[10,10],[True,30]]}],
            [feature("RIVER-1","river",{"type":"LineString","coordinates":[[10,30],[30,10]]})],
        )
        result = analyze(data)
        self.assertTrue(any("invalid LOCAL_XZ_1200 LineString" in error for error in result["errors"]))


    def test_shared_vertex_intersection_is_deduplicated(self):
        data = payload(
            [{"id":"SEG-1","coordinates":[[10,10],[20,20],[30,30]]}],
            [feature("RIVER-1","river",{"type":"LineString","coordinates":[[10,30],[20,20],[30,10]]})],
        )
        result = analyze(data)
        self.assertEqual(1,result["summary"]["crossing_count"])
        crossing = result["crossings"][0]
        self.assertEqual([0,1],crossing["route_part_indices"])
        self.assertEqual([0,1],crossing["river_part_indices"])
        self.assertEqual([20.0,20.0],crossing["intersection"])


    def test_zero_length_river_segment_is_rejected(self):
        data = payload(
            [{"id":"SEG-1","coordinates":[[10,10],[30,30]]}],
            [feature("RIVER-1","river",{"type":"LineString","coordinates":[[10,20],[10,20],[30,10]]})],
        )
        result = analyze(data)
        self.assertTrue(any("zero-length consecutive coordinates" in error for error in result["errors"]))
        self.assertEqual(0,result["summary"]["rivers"])


    def test_duplicate_route_id_is_detected_even_if_first_geometry_is_invalid(self):
        data = payload(
            [
                {"id":"SEG-1","coordinates":[[10,10],[True,30]]},
                {"id":"SEG-1","coordinates":[[10,10],[30,30]]},
            ],
            [feature("RIVER-1","river",{"type":"LineString","coordinates":[[10,30],[30,10]]})],
        )
        result = analyze(data)
        self.assertTrue(any("duplicate id 'SEG-1'" in error for error in result["errors"]))

    def test_duplicate_atlas_feature_id_is_rejected(self):
        river = feature("RIVER-1","river",{"type":"LineString","coordinates":[[10,30],[30,10]]})
        data = payload(
            [{"id":"SEG-1","coordinates":[[10,10],[30,30]]}],
            [river, river.copy()],
        )
        result = analyze(data)
        self.assertTrue(any("duplicate feature id 'RIVER-1'" in error for error in result["errors"]))


    def test_geojson_feature_collection_can_be_audited_directly(self):
        atlas = {
            "type":"FeatureCollection",
            "features":[
                feature("ROUTE-1","trade_route",{"type":"LineString","coordinates":[[10,10],[30,30]]}),
                feature("RIVER-1","river",{"type":"LineString","coordinates":[[10,30],[30,10]]}),
                feature("BRIDGE-1","bridge",{"type":"Point","coordinates":[20,20]}),
            ],
        }
        result = analyze(atlas)
        self.assertTrue(result["evaluated"])
        self.assertEqual(1,result["summary"]["route_segments"])
        self.assertEqual(1,result["summary"]["crossing_count"])
        self.assertFalse(result["crossings"][0]["approved_bridge_candidate_nearby"])
        self.assertTrue(any("not approved" in warning for warning in result["warnings"]))


    def test_geojson_audit_uses_trade_route_features_only(self):
        atlas = {
            "type":"FeatureCollection",
            "features":[
                feature("ROUTE-1","trade_route",{"type":"LineString","coordinates":[[10,10],[30,30]]}),
                feature("OTHER-LINE","road",{"type":"LineString","coordinates":[[10,10],[30,30]]}),
                feature("RIVER-1","river",{"type":"LineString","coordinates":[[10,30],[30,10]]}),
            ],
        }
        result = analyze(atlas)
        self.assertEqual(1,result["summary"]["route_segments"])
        self.assertEqual("ROUTE-1",result["crossings"][0]["route_segment_id"])

    def test_duplicate_route_id_is_detected_in_direct_geojson(self):
        atlas = {
            "type":"FeatureCollection",
            "features":[
                feature("ROUTE-1","trade_route",{"type":"LineString","coordinates":[[10,10],[True,30]]}),
                feature("ROUTE-1","trade_route",{"type":"LineString","coordinates":[[10,10],[30,30]]}),
                feature("RIVER-1","river",{"type":"LineString","coordinates":[[10,30],[30,10]]}),
            ],
        }
        result = analyze(atlas)
        self.assertTrue(any("duplicate id 'ROUTE-1'" in error for error in result["errors"]))


    def test_repository_atlas_v02_has_four_unique_route_river_crossings(self):
        import json
        from pathlib import Path

        repository_root = Path(__file__).resolve().parents[3]
        atlas_path = repository_root / "world" / "maps" / "world-atlas-v0.2.geojson"
        with atlas_path.open(encoding="utf-8") as source:
            atlas = json.load(source)

        result = analyze(atlas)
        self.assertTrue(result["evaluated"])
        self.assertEqual([], result["errors"])
        self.assertEqual(3, result["summary"]["route_segments"])
        self.assertEqual(4, result["summary"]["rivers"])
        self.assertEqual(4, result["summary"]["crossing_count"])
        self.assertEqual(3, result["summary"]["unmatched_crossings"])

        crossing = next(
            item for item in result["crossings"]
            if item["route_segment_id"] == "ROUTE-03" and item["river_id"] == "RIVER-03"
        )
        self.assertEqual([600.0, 800.0], crossing["intersection"])
        self.assertEqual(["BRIDGE-04"], [
            item["id"] for item in crossing["nearby_bridge_candidates"]
        ])
        self.assertFalse(crossing["approved_bridge_candidate_nearby"])

    def test_missing_rivers_is_warning_not_success_claim(self):
        result = analyze(payload(
            [{"id":"SEG-1","coordinates":[[10,10],[30,30]]}], []))
        self.assertTrue(result["evaluated"])
        self.assertTrue(any("no river features" in warning for warning in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
