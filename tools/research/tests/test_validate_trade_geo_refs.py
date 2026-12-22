import unittest
from tools.research.validate_trade_geo_refs import validate

def trade():
    return {
        "nodes": [{"id":"SET-A","status":"approved","atlas_feature_ref":"SET-A"}],
        "routes": [{"id":"ROUTE-A","status":"approved","atlas_trade_route_ref":"ROUTE-A","travel_route_ref":"TRAVEL-A"}],
        "edges": []
    }

def atlas(node_type="city", node_status="approved", route_type="trade_route", route_status="approved"):
    return {"type":"FeatureCollection","features":[
        {"type":"Feature","properties":{"id":"SET-A","type":node_type,"status":node_status}},
        {"type":"Feature","properties":{"id":"ROUTE-A","type":route_type,"status":route_status}}
    ]}

class TradeGeoRefsTests(unittest.TestCase):
    def test_valid_references(self):
        self.assertEqual(validate(trade(), atlas(), [{"id":"TRAVEL-A"}]), [])

    def test_unknown_atlas_feature(self):
        data=trade(); data["nodes"][0]["atlas_feature_ref"]="SET-MISSING"
        self.assertTrue(any("unknown atlas feature" in x for x in validate(data, atlas(), [{"id":"TRAVEL-A"}])))

    def test_wrong_atlas_type(self):
        self.assertTrue(any("incompatible type" in x for x in validate(trade(), atlas(node_type="river"), [{"id":"TRAVEL-A"}])))

    def test_approved_node_cannot_use_proposed_feature(self):
        self.assertTrue(any("non-approved status" in x for x in validate(trade(), atlas(node_status="proposed"), [{"id":"TRAVEL-A"}])))

    def test_trade_route_ref_type_mismatch(self):
        self.assertTrue(any("not a trade_route" in x for x in validate(trade(), atlas(route_type="river"), [{"id":"TRAVEL-A"}])))

    def test_approved_route_cannot_use_proposed_atlas_route(self):
        self.assertTrue(any("non-approved status" in x for x in validate(trade(), atlas(route_status="proposed"), [{"id":"TRAVEL-A"}])))

    def test_missing_travel_route_reference(self):
        self.assertTrue(any("absent from supplied travel registry" in x for x in validate(trade(), atlas(), [{"id":"TRAVEL-OTHER"}])))

    def test_missing_optional_registries_warn_without_crash(self):
        result=validate(trade())
        self.assertTrue(any("atlas registry not supplied" in x for x in result))
        self.assertTrue(any("travel registry not supplied" in x for x in result))

if __name__ == "__main__":
    unittest.main()
