import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "research"))
from validate_hydrology_coastline import analyze


def feature(fid, coordinates, status="proposed_algorithmic"):
    return {"type":"Feature","properties":{"id":fid,"type":"river","status":status},
            "geometry":{"type":"LineString","coordinates":coordinates}}


def hydro(*features):
    return {"type":"FeatureCollection","features":list(features)}


def outline(ring=None, status="draft"):
    return {"schema":"therian.map.layer.v1","status":status,
            "geometry":{"type":"Polygon","coordinates":[ring or [[0,0],[100,0],[100,100],[0,100],[0,0]]]}}


class HydrologyCoastlineTests(unittest.TestCase):
    def test_land_river_has_no_coast_intersection(self):
        result = analyze(hydro(feature("R1", [[10,10],[20,20]])), outline())
        self.assertEqual([], result["errors"])
        self.assertEqual(0, result["summary"]["coastline_intersections"])
        self.assertEqual("land", result["rivers"][0]["end_state"])

    def test_river_crossing_coast_is_reported(self):
        result = analyze(hydro(feature("R1", [[50,50],[110,50]])), outline())
        self.assertEqual(1, result["summary"]["coastline_intersections"])
        self.assertEqual("outside", result["rivers"][0]["end_state"])

    def test_endpoint_near_coast_without_crossing_is_only_near_candidate(self):
        result = analyze(hydro(feature("R1", [[50,50],[99,50]])), outline(), 2)
        self.assertEqual(0, result["summary"]["coastline_intersections"])
        self.assertEqual(1, result["summary"]["near_coast_endpoints"])
        self.assertEqual("land", result["rivers"][0]["end_state"])

    def test_endpoint_on_coast_is_boundary(self):
        result = analyze(hydro(feature("R1", [[50,50],[100,50]])), outline())
        self.assertEqual("boundary", result["rivers"][0]["end_state"])
        self.assertEqual(1, result["summary"]["coastline_intersections"])

    def test_unclosed_outline_is_rejected(self):
        result = analyze(hydro(feature("R1", [[10,10],[20,20]])),
                         outline([[0,0],[100,0],[100,100],[0,100]]))
        self.assertTrue(any("unclosed exterior ring" in error for error in result["errors"]))
        self.assertFalse(result["evaluated"])


    def test_self_intersecting_coastline_is_rejected(self):
        bow_tie = [[0,0],[100,100],[0,100],[100,0],[0,0]]
        result = analyze(hydro(feature("R1", [[10,10],[20,20]])), outline(bow_tie))
        self.assertTrue(any("boundary segments" in error for error in result["errors"]))
        self.assertFalse(result["evaluated"])

    def test_coastline_coordinate_outside_local_grid_is_rejected(self):
        ring = [[0,0],[1300,0],[100,100],[0,100],[0,0]]
        result = analyze(hydro(feature("R1", [[10,10],[20,20]])), outline(ring))
        self.assertTrue(any("outside LOCAL_XZ_1200" in error for error in result["errors"]))
        self.assertFalse(result["evaluated"])

    def test_duplicate_river_id_is_rejected(self):
        result = analyze(hydro(
            feature("R1", [[10,10],[20,20]]),
            feature("R1", [[20,20],[30,30]])), outline())
        self.assertTrue(any("duplicate river id" in error for error in result["errors"]))

    def test_unapproved_coastline_is_explicitly_draft(self):
        result = analyze(hydro(feature("R1", [[10,10],[20,20]])),
                         outline(status="draft"))
        self.assertTrue(any("not approved" in warning for warning in result["warnings"]))


    def test_continent_outline_v03_svg_matches_geojson_ring(self):
        import re
        geo_path = ROOT / "world" / "maps" / "continent-outline-v0.3.geojson"
        svg_path = ROOT / "world" / "maps" / "continent-outline-v0.3.svg"
        with geo_path.open(encoding="utf-8") as source:
            geo = json.load(source)
        svg = svg_path.read_text(encoding="utf-8")
        match = re.search(r'<polygon points="([^"]+)"', svg)
        self.assertIsNotNone(match)
        svg_points = [
            [float(value) for value in pair.split(",")]
            for pair in match.group(1).split()
        ]
        geo_ring = geo["geometry"]["coordinates"][0]
        self.assertEqual(geo_ring, svg_points + [svg_points[0]])

    def test_repository_hydrology_candidates_against_continent_outline_v03(self):
        hydro_path = ROOT / "world" / "maps" / "hydrology-candidates-v0.1.geojson"
        outline_path = ROOT / "world" / "maps" / "continent-outline-v0.3.geojson"
        with hydro_path.open(encoding="utf-8") as source:
            hydrology = json.load(source)
        with outline_path.open(encoding="utf-8") as source:
            coast = json.load(source)
        result = analyze(hydrology, coast)
        self.assertEqual([], result["errors"])
        self.assertEqual(7, result["summary"]["rivers"])
        self.assertEqual(5, result["summary"]["outside_vertices"])
        self.assertEqual(5, result["summary"]["coastline_intersections"])
        self.assertEqual(5, result["summary"]["near_coast_endpoints"])
        outside = {item["river_id"]: item["outside_vertex_indices"]
                   for item in result["rivers"] if item["outside_vertices"]}
        self.assertEqual({
            "RIVER-CAND-01":[30], "RIVER-CAND-04":[32],
            "RIVER-CAND-05":[31], "RIVER-CAND-06":[33],
            "RIVER-CAND-07":[33],
        }, outside)
        self.assertEqual("draft", coast["status"])
        self.assertTrue(any("not approved" in warning for warning in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
