import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "research"))
from validate_hydrology_land_boundary import analyze


def river(fid, coordinates):
    return {"type":"Feature","properties":{"id":fid,"type":"river","status":"proposed"},
            "geometry":{"type":"LineString","coordinates":coordinates}}


def layer(*features):
    return {"type":"FeatureCollection","features":list(features)}


def outline(ring, status="draft"):
    return {"status":status,"geometry":{"type":"Polygon","coordinates":[ring]}}


class HydrologyLandBoundaryTests(unittest.TestCase):
    def test_line_inside_polygon_has_no_crossings(self):
        result=analyze(layer(river("R1",[[2,2],[8,8]])),outline([[0,0],[10,0],[10,10],[0,10],[0,0]]))
        self.assertEqual([],result["errors"])
        self.assertEqual("fully_inside",result["rivers"][0]["classification"])
        self.assertEqual(0,result["summary"]["boundary_crossing"])

    def test_line_leaving_polygon_reports_boundary_intersection(self):
        result=analyze(layer(river("R1",[[5,5],[15,5]])),outline([[0,0],[10,0],[10,10],[0,10],[0,0]]))
        self.assertEqual("boundary_crossing",result["rivers"][0]["classification"])
        self.assertEqual("outside",result["rivers"][0]["end_position"])
        self.assertEqual(1,len(result["rivers"][0]["boundary_crossings"]))

    def test_line_touching_boundary_without_leaving_is_not_crossing(self):
        result=analyze(layer(river("R1",[[2,5],[0,5]])),outline([[0,0],[10,0],[10,10],[0,10],[0,0]]))
        self.assertEqual("fully_inside",result["rivers"][0]["classification"])
        self.assertEqual("boundary",result["rivers"][0]["end_position"])

    def test_open_or_invalid_outline_is_rejected(self):
        result=analyze(layer(river("R1",[[2,2],[8,8]])),outline([[0,0],[10,0],[10,10],[0,10]]))
        self.assertTrue(any("not closed" in e for e in result["errors"]))


    def test_self_intersecting_outline_is_rejected(self):
        bowtie=[[0,0],[10,10],[0,10],[10,0],[0,0]]
        result=analyze(layer(river("R1",[[2,2],[8,8]])),outline(bowtie))
        self.assertTrue(any("self-intersection" in e for e in result["errors"]))
        self.assertFalse(result["evaluated"])

    def test_zero_length_outline_edge_is_rejected(self):
        ring=[[0,0],[10,0],[10,0],[10,10],[0,10],[0,0]]
        result=analyze(layer(river("R1",[[2,2],[8,8]])),outline(ring))
        self.assertTrue(any("zero-length edge" in e for e in result["errors"]))
        self.assertFalse(result["evaluated"])

    def test_duplicate_river_id_is_rejected(self):
        result=analyze(layer(river("R1",[[2,2],[8,8]]),river("R1",[[2,8],[8,2]])),outline([[0,0],[10,0],[10,10],[0,10],[0,0]]))
        self.assertTrue(any("duplicate river id" in e for e in result["errors"]))

    def test_unapproved_outline_warns(self):
        result=analyze(layer(river("R1",[[2,2],[8,8]])),outline([[0,0],[10,0],[10,10],[0,10],[0,0]],"draft"))
        self.assertTrue(any("not approved" in w for w in result["warnings"]))


    def test_repository_atlas_rivers_against_continent_outline_v03(self):
        with (ROOT/"world/maps/world-atlas-v0.2.geojson").open(encoding="utf-8") as f:
            atlas=json.load(f)
        with (ROOT/"world/maps/continent-outline-v0.3.geojson").open(encoding="utf-8") as f:
            land=json.load(f)
        result=analyze(atlas,land)
        self.assertEqual([],result["errors"])
        self.assertEqual(4,result["summary"]["rivers"])
        self.assertEqual(2,result["summary"]["fully_inside"])
        self.assertEqual(2,result["summary"]["boundary_crossing"])
        self.assertEqual(2,result["summary"]["outside_endpoints"])
        by_id={x["id"]:x for x in result["rivers"]}
        self.assertEqual("fully_inside",by_id["RIVER-01"]["classification"])
        self.assertEqual("fully_inside",by_id["RIVER-02"]["classification"])
        self.assertEqual("boundary_crossing",by_id["RIVER-03"]["classification"])
        self.assertEqual("boundary_crossing",by_id["RIVER-04"]["classification"])

    def test_repository_candidates_against_continent_outline_v03(self):
        with (ROOT/"world/maps/hydrology-candidates-v0.1.geojson").open(encoding="utf-8") as f:
            rivers=json.load(f)
        with (ROOT/"world/maps/continent-outline-v0.3.geojson").open(encoding="utf-8") as f:
            land=json.load(f)
        result=analyze(rivers,land)
        self.assertEqual([],result["errors"])
        self.assertEqual(7,result["summary"]["rivers"])
        self.assertEqual(2,result["summary"]["fully_inside"])
        self.assertEqual(5,result["summary"]["boundary_crossing"])
        self.assertEqual(5,result["summary"]["outside_endpoints"])
        self.assertEqual(5,result["summary"]["outside_vertices"])
        by_id={x["id"]:x for x in result["rivers"]}
        self.assertEqual("fully_inside",by_id["RIVER-CAND-02"]["classification"])
        self.assertEqual("fully_inside",by_id["RIVER-CAND-03"]["classification"])
        self.assertEqual("boundary_crossing",by_id["RIVER-CAND-01"]["classification"])
        self.assertEqual("boundary_crossing",by_id["RIVER-CAND-04"]["classification"])
        self.assertEqual("boundary_crossing",by_id["RIVER-CAND-05"]["classification"])
        self.assertEqual("boundary_crossing",by_id["RIVER-CAND-06"]["classification"])
        self.assertEqual("boundary_crossing",by_id["RIVER-CAND-07"]["classification"])
        self.assertTrue(any("shoreline classifications are draft-only" in w for w in result["warnings"]))


if __name__=="__main__":
    unittest.main()
