import unittest
import json
from pathlib import Path
from tools.research.validate_trade_water_crossings import audit_trade_water_crossings, validate_bridge_span_endpoints, validate_bridge_approaches

def feature(fid, kind, coords, status="proposed", geom="LineString"):
    return {"type":"Feature","properties":{"id":fid,"type":kind,"status":status},"geometry":{"type":geom,"coordinates":coords}}

class TradeWaterCrossingTests(unittest.TestCase):
    def test_crossing_with_nearby_bridge(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[5,0],[5,10]]),
            feature("BRIDGE-A","bridge",[5,5],geom="Point")
        ]}
        report=audit_trade_water_crossings(atlas,1)
        self.assertEqual(report["summary"]["crossings"],1)
        self.assertEqual(report["summary"]["unbridged"],0)
        self.assertEqual(report["crossings"][0]["bridge_id"],"BRIDGE-A")

    def test_crossing_without_bridge_is_warning(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[5,0],[5,10]])
        ]}
        report=audit_trade_water_crossings(atlas,1)
        self.assertEqual(report["summary"]["unbridged"],1)
        self.assertTrue(report["warnings"])

    def test_far_bridge_does_not_match(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[5,0],[5,10]]),
            feature("BRIDGE-A","bridge",[9,9],geom="Point")
        ]}
        report=audit_trade_water_crossings(atlas,1)
        self.assertEqual(report["crossings"][0]["bridge_id"],None)

    def test_unapproved_bridge_is_warning(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]],"approved"),
            feature("RIVER-A","river",[[5,0],[5,10]],"approved"),
            feature("BRIDGE-A","bridge",[5,5],"proposed","Point")
        ]}
        report=audit_trade_water_crossings(atlas,1)
        self.assertTrue(any("non-approved status" in x for x in report["warnings"]))

    def test_no_crossing(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[0,8],[10,8]])
        ]}
        report=audit_trade_water_crossings(atlas)
        self.assertEqual(report["summary"]["crossings"],0)

    def test_optional_no_bridges_does_not_crash(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[5,0],[5,10]])
        ]}
        report=audit_trade_water_crossings(atlas)
        self.assertEqual(report["summary"]["unbridged"],1)

    def test_shared_bridge_dependency_is_reported_across_routes(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("ROUTE-B","trade_route",[[0,6],[10,6]]),
            feature("RIVER-A","river",[[5,0],[5,10]]),
            feature("BRIDGE-A","bridge",[5,5.5],"approved","Point")
        ]}
        report=audit_trade_water_crossings(atlas,1)
        self.assertEqual(1, report["summary"]["shared_bridge_count"])
        dependency=report["shared_bridge_dependencies"][0]
        self.assertEqual("BRIDGE-A", dependency["bridge_id"])
        self.assertEqual(["ROUTE-A","ROUTE-B"], dependency["route_ids"])
        self.assertTrue(dependency["bridge_status_confirmed"])

    def test_bridge_used_by_one_route_is_not_shared(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[5,0],[5,10]]),
            feature("BRIDGE-A","bridge",[5,5],"proposed","Point")
        ]}
        report=audit_trade_water_crossings(atlas,1)
        self.assertEqual(0, report["summary"]["shared_bridge_count"])
        self.assertEqual(["ROUTE-A"], report["bridge_dependencies"][0]["route_ids"])
        self.assertFalse(report["bridge_dependencies"][0]["bridge_status_confirmed"])

    def test_route_endpoints_resolve_to_settlement_points(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("CITY-A","city",[0,5],geom="Point"),
            feature("PORT-A","port",[10,5],geom="Point")
        ]}
        report=audit_trade_water_crossings(atlas,1)
        self.assertEqual(0, report["summary"]["unmatched_route_endpoints"])
        self.assertEqual(["CITY-A","PORT-A"], [item["settlement_id"] for item in report["route_endpoint_dependencies"]])

    def test_unmatched_route_endpoint_is_reported(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("CITY-A","city",[0,5],geom="Point")
        ]}
        report=audit_trade_water_crossings(atlas,1)
        self.assertEqual(1, report["summary"]["unmatched_route_endpoints"])
        self.assertIsNone(report["route_endpoint_dependencies"][1]["settlement_id"])
    def test_settlement_tolerance_is_independent_from_bridge_tolerance(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("CITY-A","city",[5,5],geom="Point")
        ]}
        report=audit_trade_water_crossings(atlas,8,1)
        self.assertEqual(2, report["summary"]["unmatched_route_endpoints"])

    def test_bridge_with_wrong_route_reference_is_not_matched(self):
        bridge = feature("BRIDGE-A", "bridge", [5,5], geom="Point")
        bridge["properties"].update({"route_id":"ROUTE-OTHER","river_id":"RIVER-A"})
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[5,0],[5,10]]),
            bridge
        ]}
        report=audit_trade_water_crossings(atlas,1)
        self.assertIsNone(report["crossings"][0]["bridge_id"])
        self.assertEqual(["BRIDGE-A"], report["crossings"][0]["nearby_bridge_ref_mismatches"])
        self.assertEqual(1, report["summary"]["unbridged"])

    def test_bridge_with_wrong_river_reference_is_not_matched(self):
        bridge = feature("BRIDGE-A", "bridge", [5,5], geom="Point")
        bridge["properties"].update({"route_id":"ROUTE-A","river_id":"RIVER-OTHER"})
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[5,0],[5,10]]),
            bridge
        ]}
        report=audit_trade_water_crossings(atlas,1)
        self.assertIsNone(report["crossings"][0]["bridge_id"])
        self.assertEqual(["BRIDGE-A"], report["crossings"][0]["nearby_bridge_ref_mismatches"])

    def test_bridge_with_matching_route_and_river_references_is_matched(self):
        bridge = feature("BRIDGE-A", "bridge", [5,5], "approved", "Point")
        bridge["properties"].update({"route_id":"ROUTE-A","river_id":"RIVER-A"})
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[5,0],[5,10]]),
            bridge
        ]}
        report=audit_trade_water_crossings(atlas,1)
        self.assertEqual("BRIDGE-A", report["crossings"][0]["bridge_id"])
        self.assertEqual("LineString", report["crossings"][0]["bridge_geometry_type"])
        self.assertEqual(0, report["summary"]["unbridged"])

    def test_invalid_atlas_fails_clearly(self):
        with self.assertRaises(ValueError):
            audit_trade_water_crossings({"features":[]})


    def test_current_atlas_bridge_markers_do_not_cover_trade_river_crossings(self):
        repo_root = Path(__file__).resolve().parents[3]
        atlas_path = repo_root / "world" / "maps" / "world-atlas-v0.2.geojson"
        atlas = json.loads(atlas_path.read_text(encoding="utf-8"))

        report = audit_trade_water_crossings(atlas, bridge_tolerance=8.0)

        self.assertEqual(report["summary"]["crossings"], 4)
        self.assertEqual(report["summary"]["unbridged"], 3)
        self.assertEqual(
            [item["bridge_id"] for item in report["crossings"]],
            [None, None, "BRIDGE-04", None],
        )

    def test_bridge_span_line_matches_crossing_when_intersection_lies_on_span(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[5,0],[5,10]]),
            feature("BRIDGE-A","bridge",[[4,5],[6,5]],"approved","LineString")
        ]}
        report=audit_trade_water_crossings(atlas,0.01)
        self.assertEqual(1, report["summary"]["crossings"])
        self.assertEqual("BRIDGE-A", report["crossings"][0]["bridge_id"])
        self.assertEqual(0, report["summary"]["unbridged"])

    def test_bridge_span_nearby_but_not_covering_crossing_does_not_match(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[5,0],[5,10]]),
            feature("BRIDGE-A","bridge",[[6,5],[8,5]],"approved","LineString")
        ]}
        report=audit_trade_water_crossings(atlas,0.5)
        self.assertIsNone(report["crossings"][0]["bridge_id"])
        self.assertEqual(1, report["summary"]["unbridged"])

    def test_bridge_span_geometry_respects_route_and_river_references(self):
        bridge=feature("BRIDGE-A","bridge",[[4,5],[6,5]],"approved","LineString")
        bridge["properties"].update({"route_id":"ROUTE-OTHER","river_id":"RIVER-A"})
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[5,0],[5,10]]),
            bridge
        ]}
        report=audit_trade_water_crossings(atlas,1)
        self.assertIsNone(report["crossings"][0]["bridge_id"])
        self.assertEqual(["BRIDGE-A"],report["crossings"][0]["nearby_bridge_ref_mismatches"])

    def test_legacy_bridge_point_remains_supported(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[5,0],[5,10]]),
            feature("BRIDGE-A","bridge",[5,5],"approved","Point")
        ]}
        report=audit_trade_water_crossings(atlas,0)
        self.assertEqual("BRIDGE-A",report["crossings"][0]["bridge_id"])
        self.assertEqual("Point",report["crossings"][0]["bridge_geometry_type"])



    def test_degenerate_bridge_span_does_not_match_as_physical_span(self):
        atlas={"type":"FeatureCollection","features":[
            feature("ROUTE-A","trade_route",[[0,5],[10,5]]),
            feature("RIVER-A","river",[[5,0],[5,10]]),
            feature("BRIDGE-A","bridge",[[5,5],[5,5]],"approved","LineString")
        ]}
        report=audit_trade_water_crossings(atlas,0)
        self.assertIsNone(report["crossings"][0]["bridge_id"])
        self.assertEqual(1,report["summary"]["unbridged"])


    def test_bridge_span_endpoints_on_both_banks_are_valid(self):
        land=[[True,True,False,True,True] for _ in range(5)]
        result=validate_bridge_span_endpoints(
            {"type":"LineString","coordinates":[[1,2],[3,2]]},land
        )
        self.assertTrue(result["valid"])
        self.assertTrue(all(item["on_land"] for item in result["endpoints"]))

    def test_bridge_span_endpoint_in_water_is_invalid(self):
        land=[[True,True,False,True,True] for _ in range(5)]
        result=validate_bridge_span_endpoints(
            {"type":"LineString","coordinates":[[1,2],[2,2]]},land
        )
        self.assertFalse(result["valid"])
        self.assertFalse(result["endpoints"][1]["on_land"])

    def test_bridge_span_endpoint_outside_land_mask_is_invalid(self):
        land=[[True]*5 for _ in range(5)]
        result=validate_bridge_span_endpoints(
            {"type":"LineString","coordinates":[[1,2],[8,2]]},land
        )
        self.assertFalse(result["valid"])
        self.assertFalse(result["endpoints"][1]["in_bounds"])

    def test_bridge_span_endpoint_validator_rejects_ragged_land_mask(self):
        with self.assertRaisesRegex(ValueError,"rectangular 2D list"):
            validate_bridge_span_endpoints(
                {"type":"LineString","coordinates":[[0,0],[1,1]]},
                [[True,True],[True]]
            )


    def _bridge_approach_fixture(self):
        bridge={"id":"BRIDGE-A","geometry":{"type":"LineString","coordinates":[[2,5],[8,5]]}}
        routes=[{"id":"ROUTE-A","geometry":{"type":"LineString","coordinates":[[0,5],[1,5]]}},
                {"id":"ROUTE-B","geometry":{"type":"LineString","coordinates":[[9,5],[10,5]]}}]
        approaches=[
            {"type":"Feature","properties":{"id":"APPROACH-A","bridge_id":"BRIDGE-A","route_id":"ROUTE-A","bank":"start"},
             "geometry":{"type":"LineString","coordinates":[[2,5],[1,5]]}},
            {"type":"Feature","properties":{"id":"APPROACH-B","bridge_id":"BRIDGE-A","route_id":"ROUTE-B","bank":"end"},
             "geometry":{"type":"LineString","coordinates":[[8,5],[9,5]]}},
        ]
        return bridge, approaches, routes, [[True]*12 for _ in range(12)]

    def test_both_bridge_approaches_connect_to_banks_and_routes(self):
        bridge, approaches, routes, walkable=self._bridge_approach_fixture()
        result=validate_bridge_approaches(bridge,approaches,routes,walkable)
        self.assertTrue(result["valid"])
        self.assertEqual(2,len(result["approaches"]))
        self.assertEqual([],result["errors"])

    def test_approach_start_disconnected_from_bridge_bank_is_invalid(self):
        bridge, approaches, routes, walkable=self._bridge_approach_fixture()
        approaches[0]["geometry"]["coordinates"][0]=[3,5]
        result=validate_bridge_approaches(bridge,approaches,routes,walkable,0.25,1)
        self.assertFalse(result["valid"])
        self.assertTrue(any("disconnected from bridge bank" in x for x in result["errors"]))

    def test_approach_end_disconnected_from_referenced_route_is_invalid(self):
        bridge, approaches, routes, walkable=self._bridge_approach_fixture()
        approaches[0]["geometry"]["coordinates"][-1]=[4,5]
        result=validate_bridge_approaches(bridge,approaches,routes,walkable,1,0.25)
        self.assertFalse(result["valid"])
        self.assertTrue(any("disconnected from referenced route" in x for x in result["errors"]))

    def test_missing_referenced_route_is_invalid(self):
        bridge, approaches, routes, walkable=self._bridge_approach_fixture()
        approaches[0]["properties"]["route_id"]="ROUTE-MISSING"
        result=validate_bridge_approaches(bridge,approaches,routes,walkable)
        self.assertFalse(result["valid"])
        self.assertTrue(any("route does not exist" in x for x in result["errors"]))

    def test_approach_crossing_water_is_invalid(self):
        bridge, approaches, routes, walkable=self._bridge_approach_fixture()
        walkable[5][1]=False
        result=validate_bridge_approaches(bridge,approaches,routes,walkable)
        self.assertFalse(result["valid"])
        self.assertTrue(any("non-walkable" in x for x in result["errors"]))

    def test_both_bridge_banks_require_approaches(self):
        bridge, approaches, routes, walkable=self._bridge_approach_fixture()
        result=validate_bridge_approaches(bridge,approaches[:1],routes,walkable)
        self.assertFalse(result["valid"])
        self.assertTrue(any("both bridge banks" in x for x in result["errors"]))

    def test_duplicate_approach_for_same_bank_is_invalid(self):
        bridge, approaches, routes, walkable=self._bridge_approach_fixture()
        duplicate=dict(approaches[0])
        duplicate["properties"]=dict(approaches[0]["properties"],id="APPROACH-DUP")
        approaches.append(duplicate)
        result=validate_bridge_approaches(bridge,approaches,routes,walkable)
        self.assertFalse(result["valid"])
        self.assertTrue(any("duplicate approach" in x for x in result["errors"]))

    def test_approach_for_another_bridge_is_ignored(self):
        bridge, approaches, routes, walkable=self._bridge_approach_fixture()
        approaches[0]["properties"]["bridge_id"]="BRIDGE-OTHER"
        result=validate_bridge_approaches(bridge,approaches,routes,walkable)
        self.assertFalse(result["valid"])
        self.assertEqual(1,len(result["approaches"]))


    def test_duplicate_route_ids_block_approach_validation(self):
        bridge, approaches, routes, walkable=self._bridge_approach_fixture()
        routes.append(dict(routes[0]))
        result=validate_bridge_approaches(bridge,approaches,routes,walkable)
        self.assertFalse(result["valid"])
        self.assertTrue(any("duplicate route IDs" in x for x in result["errors"]))

    def test_duplicate_approach_ids_are_reported(self):
        bridge, approaches, routes, walkable=self._bridge_approach_fixture()
        approaches[1]["properties"]["id"]="APPROACH-A"
        result=validate_bridge_approaches(bridge,approaches,routes,walkable)
        self.assertFalse(result["valid"])
        self.assertTrue(any("duplicate approach id" in x for x in result["errors"]))

    def test_non_finite_bridge_endpoint_is_rejected(self):
        bridge, approaches, routes, walkable=self._bridge_approach_fixture()
        bridge["geometry"]["coordinates"][0][0]=float("nan")
        with self.assertRaisesRegex(ValueError,"finite numeric pairs"):
            validate_bridge_approaches(bridge,approaches,routes,walkable)

if __name__ == "__main__":
    unittest.main()
