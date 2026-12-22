"""Synthetic tests for polygon topology diagnostics."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from validate_polygon_topology import audit_polygon_layers, polygons_overlap


def polygon(fid,kind,ring):
    return {"type":"Feature","properties":{"id":fid,"type":kind},
            "geometry":{"type":"Polygon","coordinates":[ring]}}


class PolygonTopologyTests(unittest.TestCase):
    def setUp(self):
        self.outline={"geometry":{"type":"Polygon","coordinates":[[
            [0,0],[20,0],[20,20],[0,20],[0,0]
        ]]}}
    def test_shared_border_is_not_overlap(self):
        a=[[1,1],[10,1],[10,10],[1,10],[1,1]]
        b=[[10,1],[19,1],[19,10],[10,10],[10,1]]
        self.assertFalse(polygons_overlap(a,b))
    def test_interior_overlap_is_detected(self):
        a=[[1,1],[12,1],[12,12],[1,12],[1,1]]
        b=[[8,8],[18,8],[18,18],[8,18],[8,8]]
        self.assertTrue(polygons_overlap(a,b))
    def test_region_vertex_outside_coast_is_warned(self):
        atlas={"features":[polygon("REG-A","natural_region",
            [[2,2],[25,2],[25,8],[2,8],[2,2]])]}
        warnings=audit_polygon_layers(self.outline,atlas)
        self.assertTrue(any("outside draft coastline" in w for w in warnings))
    def test_overlapping_regions_warned(self):
        atlas={"features":[
            polygon("REG-A","natural_region",[[1,1],[12,1],[12,12],[1,12],[1,1]]),
            polygon("REG-B","natural_region",[[8,8],[18,8],[18,18],[8,18],[8,8]])
        ]}
        warnings=audit_polygon_layers(self.outline,atlas)
        self.assertTrue(any("REG-A overlaps REG-B" in w for w in warnings))
    def test_different_polygon_classes_are_not_compared(self):
        atlas={"features":[
            polygon("REG-A","natural_region",[[1,1],[12,1],[12,12],[1,12],[1,1]]),
            polygon("KING-A","political_region",[[8,8],[18,8],[18,18],[8,18],[8,8]])
        ]}
        warnings=audit_polygon_layers(self.outline,atlas)
        self.assertFalse(any("overlaps" in w for w in warnings))


if __name__=="__main__":
    unittest.main()
