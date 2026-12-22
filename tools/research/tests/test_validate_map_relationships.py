"""Synthetic tests for cross-layer map geometry checks."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validate_map_relationships import audit_relationships, compare_atlases


def outline():
    return {"geometry": {"type": "Polygon", "coordinates": [[[0,0],[10,0],[10,10],[0,10],[0,0]]]}}


def feature(fid, kind, geometry, status="proposed"):
    return {"type":"Feature","properties":{"id":fid,"type":kind,"status":status},"geometry":geometry}


class MapRelationshipTests(unittest.TestCase):
    def test_settlement_inside_outline_has_no_warning(self):
        atlas={"features":[feature("SET-A","city",{"type":"Point","coordinates":[5,5]})]}
        errors,warnings=audit_relationships(outline(),atlas)
        self.assertEqual([],errors)
        self.assertEqual([],warnings)

    def test_settlement_outside_outline_warned(self):
        atlas={"features":[feature("SET-A","city",{"type":"Point","coordinates":[15,5]})]}
        _,warnings=audit_relationships(outline(),atlas)
        self.assertTrue(any("outside draft land outline" in w for w in warnings))

    def test_boundary_settlement_is_not_hard_error(self):
        atlas={"features":[feature("SET-A","city",{"type":"Point","coordinates":[0,5]})]}
        errors,warnings=audit_relationships(outline(),atlas)
        self.assertEqual([],errors)
        self.assertTrue(any("coastline boundary" in w for w in warnings))

    def test_river_without_coast_crossing_warned(self):
        atlas={"features":[feature("RIVER-A","river",{"type":"LineString","coordinates":[[2,2],[8,8]]})]}
        _,warnings=audit_relationships(outline(),atlas)
        self.assertTrue(any("no proper coastline crossing" in w for w in warnings))

    def test_route_endpoint_must_match_point_feature(self):
        atlas={"features":[
            feature("SET-A","city",{"type":"Point","coordinates":[2,2]}),
            feature("ROUTE-A","trade_route",{"type":"LineString","coordinates":[[2,2],[8,8]]})
        ]}
        _,warnings=audit_relationships(outline(),atlas)
        self.assertTrue(any("end: endpoint does not match" in w for w in warnings))

    def test_atlas_comparison_detects_additions_and_geometry_changes(self):
        old={"features":[feature("SET-A","city",{"type":"Point","coordinates":[1,1]})]}
        new={"features":[feature("SET-A","city",{"type":"Point","coordinates":[2,2]}),
                         feature("SET-B","village",{"type":"Point","coordinates":[3,3]})]}
        result=compare_atlases(old,new)
        self.assertEqual(["SET-B"],result["added_ids"])
        self.assertEqual(["SET-A"],result["changed"])
        self.assertEqual([],result["removed_ids"])


if __name__ == "__main__":
    unittest.main()
