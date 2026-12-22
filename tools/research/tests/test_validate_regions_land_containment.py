import json
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"tools"/"research"))
from validate_regions_land_containment import analyze


def region(fid,ring,kind="natural_region"):
    return {"type":"Feature","properties":{"id":fid,"type":kind,"status":"proposed"},
            "geometry":{"type":"Polygon","coordinates":[ring]}}


def atlas(*features):
    return {"type":"FeatureCollection","features":list(features)}


def land(ring,status="draft"):
    return {"status":status,"geometry":{"type":"Polygon","coordinates":[ring]}}


SQUARE=[[0,0],[10,0],[10,10],[0,10],[0,0]]


class RegionLandContainmentTests(unittest.TestCase):
    def test_region_inside_outline(self):
        result=analyze(atlas(region("R1",[[2,2],[8,2],[8,8],[2,8],[2,2]])),land(SQUARE))
        self.assertEqual("within_outline",result["polygons"][0]["classification"])
        self.assertEqual(0,result["summary"]["outside_vertices"])

    def test_region_crossing_outline(self):
        result=analyze(atlas(region("R1",[[-2,2],[8,2],[8,8],[-2,8],[-2,2]])),land(SQUARE))
        self.assertEqual("crosses_outline",result["polygons"][0]["classification"])
        self.assertGreater(result["summary"]["boundary_intersections"],0)

    def test_region_outside_outline(self):
        result=analyze(atlas(region("R1",[[20,20],[30,20],[30,30],[20,30],[20,20]])),land(SQUARE))
        self.assertEqual("outside_or_disjoint",result["polygons"][0]["classification"])


    def test_self_intersecting_region_ring_is_rejected(self):
        bowtie=[[1,1],[9,9],[1,9],[9,1],[1,1]]
        result=analyze(atlas(region("R1",bowtie)),land(SQUARE))
        self.assertTrue(any("self-intersection" in e for e in result["errors"]))
        self.assertEqual(0,result["summary"]["polygons"])

    def test_zero_length_region_edge_is_rejected(self):
        ring=[[1,1],[9,1],[9,1],[9,9],[1,9],[1,1]]
        result=analyze(atlas(region("R1",ring)),land(SQUARE))
        self.assertTrue(any("zero-length edge" in e for e in result["errors"]))
        self.assertEqual(0,result["summary"]["polygons"])

    def test_duplicate_region_id_is_rejected(self):
        item=region("R1",[[2,2],[8,2],[8,8],[2,8],[2,2]])
        result=analyze(atlas(item,item),land(SQUARE))
        self.assertTrue(any("duplicate region id" in e for e in result["errors"]))

    def test_open_outline_is_rejected(self):
        result=analyze(atlas(region("R1",[[2,2],[8,2],[8,8],[2,8],[2,2]])),
                       land([[0,0],[10,0],[10,10],[0,10]]))
        self.assertTrue(any("not closed" in e for e in result["errors"]))

    def test_unapproved_outline_warns(self):
        result=analyze(atlas(region("R1",[[2,2],[8,2],[8,8],[2,8],[2,2]])),
                       land(SQUARE,"draft"))
        self.assertTrue(any("not approved" in w for w in result["warnings"]))

    def test_repository_atlas_regions_against_continent_outline_v03(self):
        with (ROOT/"world/maps/world-atlas-v0.2.geojson").open(encoding="utf-8") as f:
            data=json.load(f)
        with (ROOT/"world/maps/continent-outline-v0.3.geojson").open(encoding="utf-8") as f:
            outline_data=json.load(f)
        result=analyze(data,outline_data)
        self.assertEqual([],result["errors"])
        self.assertEqual(8,result["summary"]["polygons"])
        self.assertEqual(1,result["summary"]["within_outline"])
        self.assertEqual(7,result["summary"]["crosses_outline"])
        self.assertEqual(0,result["summary"]["outside_or_disjoint"])
        self.assertEqual(11,result["summary"]["outside_vertices"])
        self.assertEqual(24,result["summary"]["boundary_intersections"])
        by_id={x["id"]:x for x in result["polygons"]}
        self.assertEqual("within_outline",by_id["REG-WEST-VALLEYS"]["classification"])
        self.assertEqual("crosses_outline",by_id["REG-SOUTH-COAST"]["classification"])


if __name__=="__main__":
    unittest.main()
