import unittest

from tools.research.validate_trade_segment_dependencies import analyze


def network(nodes, segments, edges):
    return {
        "nodes": [{"id": node, "status": "approved"} for node in nodes],
        "route_segments": [{"id": segment, "status": "approved"} for segment in segments],
        "edges": edges,
    }


def edge(identifier, start, end, refs, status="active"):
    return {"id": identifier, "from_node_id": start, "to_node_id": end,
            "route_segment_refs": refs, "status": status}


class TradeSegmentDependencyTests(unittest.TestCase):
    def test_single_segment_failure_disconnects_chain(self):
        data = network(["A", "B", "C"], ["S-AB", "S-BC"], [
            edge("E-AB", "A", "B", ["S-AB"]), edge("E-BC", "B", "C", ["S-BC"])])
        result = analyze(data, "A", "C")
        self.assertTrue(result["target_reachable"])
        self.assertEqual(["S-AB", "S-BC"], result["critical_segments"])

    def test_alternative_physical_segments_preserve_reachability(self):
        data = network(["A", "B", "C", "D"], ["S-AB", "S-BD", "S-AC", "S-CD"], [
            edge("E-AB", "A", "B", ["S-AB"]), edge("E-BD", "B", "D", ["S-BD"]),
            edge("E-AC", "A", "C", ["S-AC"]), edge("E-CD", "C", "D", ["S-CD"])])
        result = analyze(data, "A", "D")
        self.assertTrue(result["target_reachable"])
        self.assertEqual([], result["critical_segments"])

    def test_shared_segment_is_detected_across_trade_edges(self):
        data = network(["A", "B", "C", "D"], ["S-SHARED", "S-BD", "S-CD"], [
            edge("E-AB", "A", "B", ["S-SHARED"]), edge("E-AC", "A", "C", ["S-SHARED"]),
            edge("E-BD", "B", "D", ["S-BD"]), edge("E-CD", "C", "D", ["S-CD"])])
        result = analyze(data, "A", "D")
        self.assertEqual({"S-SHARED": ["E-AB", "E-AC"]}, result["shared_segment_dependencies"])
        self.assertEqual(["S-SHARED"], result["critical_segments"])

    def test_inactive_edge_does_not_create_dependency(self):
        result = analyze(network(["A", "B"], ["S-AB"],
                                 [edge("E-AB", "A", "B", ["S-AB"], "suspended")]), "A", "B")
        self.assertEqual(0, result["active_trade_edge_count"])
        self.assertEqual({}, result["shared_segment_dependencies"])

    def test_active_edge_requires_segment_refs(self):
        result = analyze(network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", [])]), "A", "B")
        self.assertTrue(any("requires non-empty route_segment_refs" in e for e in result["errors"]))
        self.assertFalse(result["target_reachable"])

    def test_unknown_segment_ref_is_rejected(self):
        result = analyze(network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-X"])]), "A", "B")
        self.assertTrue(any("unknown route_segment_ref" in e for e in result["errors"]))

    def test_unapproved_segment_blocks_edge(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-AB"])])
        data["route_segments"][0]["status"] = "proposed"
        result = analyze(data, "A", "B")
        self.assertTrue(any("is not approved" in e for e in result["errors"]))
        self.assertFalse(result["target_reachable"])

    def test_duplicate_edge_id_is_rejected_even_if_first_invalid(self):
        data = network(["A", "B"], ["S-AB"], [
            edge("E-AB", "A", "MISSING", ["S-AB"]), edge("E-AB", "A", "B", ["S-AB"])])
        result = analyze(data, "A", "B")
        self.assertTrue(any("duplicate edge id" in e for e in result["errors"]))
        self.assertEqual(0, result["active_trade_edge_count"])

    def test_unknown_edge_status_is_rejected(self):
        result = analyze(network(["A", "B"], ["S-AB"],
                                 [edge("E-AB", "A", "B", ["S-AB"], "enabled")]), "A", "B")
        self.assertTrue(any("unknown edge status" in e for e in result["errors"]))
        self.assertEqual(0, result["active_trade_edge_count"])

    def test_non_string_edge_status_is_rejected(self):
        item = edge("E-AB", "A", "B", ["S-AB"])
        item["status"] = {"active": True}
        result = analyze(network(["A", "B"], ["S-AB"], [item]), "A", "B")
        self.assertTrue(any("unknown edge status" in e for e in result["errors"]))

    def test_duplicate_segment_refs_are_rejected(self):
        result = analyze(network(["A", "B"], ["S-AB"],
                                 [edge("E-AB", "A", "B", ["S-AB", "S-AB"])]), "A", "B")
        self.assertTrue(any("duplicate route_segment_refs" in e for e in result["errors"]))


    def test_ordered_segments_must_share_junction(self):
        data = network(["A", "B"], ["S-1", "S-2"], [
            edge("E-AB", "A", "B", ["S-1", "S-2"])])
        data["route_segments"][0].update({"from_junction_id":"J-A","to_junction_id":"J-B"})
        data["route_segments"][1].update({"from_junction_id":"J-B","to_junction_id":"J-C"})
        result = analyze(data, "A", "B")
        self.assertTrue(result["target_reachable"])
        self.assertFalse(any("discontinuous route segment chain" in e for e in result["errors"]))

    def test_discontinuous_segment_chain_is_rejected(self):
        data = network(["A", "B"], ["S-1", "S-2"], [
            edge("E-AB", "A", "B", ["S-1", "S-2"])])
        data["route_segments"][0].update({"from_junction_id":"J-A","to_junction_id":"J-B"})
        data["route_segments"][1].update({"from_junction_id":"J-X","to_junction_id":"J-C"})
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertTrue(any("discontinuous route segment chain" in e for e in result["errors"]))

    def test_partial_segment_junction_metadata_is_rejected(self):
        data = network(["A", "B"], ["S-1"], [edge("E-AB", "A", "B", ["S-1"])])
        data["route_segments"][0]["from_junction_id"] = "J-A"
        result = analyze(data, "A", "B")
        self.assertTrue(any("both junction refs must be supplied together" in e for e in result["errors"]))
        self.assertEqual(0, result["active_trade_edge_count"])
        self.assertFalse(result["target_reachable"])


    def test_route_endpoints_match_trade_nodes(self):
        data = network(["A", "B"], ["S-1", "S-2"], [
            edge("E-AB", "A", "B", ["S-1", "S-2"])])
        data["nodes"][0]["junction_id"] = "J-A"
        data["nodes"][1]["junction_id"] = "J-C"
        data["route_segments"][0].update({"from_junction_id":"J-A","to_junction_id":"J-B"})
        data["route_segments"][1].update({"from_junction_id":"J-B","to_junction_id":"J-C"})
        result = analyze(data, "A", "B")
        self.assertTrue(result["target_reachable"])
        self.assertFalse(any("does not match" in e for e in result["errors"]))

    def test_route_start_must_match_source_trade_node(self):
        data = network(["A", "B"], ["S-1"], [edge("E-AB", "A", "B", ["S-1"])])
        data["nodes"][0]["junction_id"] = "J-WRONG"
        data["nodes"][1]["junction_id"] = "J-B"
        data["route_segments"][0].update({"from_junction_id":"J-A","to_junction_id":"J-B"})
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertTrue(any("route start junction does not match source node" in e for e in result["errors"]))

    def test_route_end_must_match_destination_trade_node(self):
        data = network(["A", "B"], ["S-1"], [edge("E-AB", "A", "B", ["S-1"])])
        data["nodes"][0]["junction_id"] = "J-A"
        data["nodes"][1]["junction_id"] = "J-WRONG"
        data["route_segments"][0].update({"from_junction_id":"J-A","to_junction_id":"J-B"})
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertTrue(any("route end junction does not match destination node" in e for e in result["errors"]))

    def test_missing_node_junction_is_warning_not_proof(self):
        data = network(["A", "B"], ["S-1"], [edge("E-AB", "A", "B", ["S-1"])])
        data["route_segments"][0].update({"from_junction_id":"J-A","to_junction_id":"J-B"})
        result = analyze(data, "A", "B")
        self.assertTrue(result["target_reachable"])
        self.assertTrue(any("node junction_id is missing" in w for w in result["warnings"]))


    def test_segment_geometry_matches_registered_junction_coordinates(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-AB"])])
        data["nodes"][0].update({"junction_id":"J-A","local_position":{"x":10,"z":20}})
        data["nodes"][1].update({"junction_id":"J-B","local_position":{"x":30,"z":40}})
        data["route_junctions"] = [
            {"id":"J-A","status":"approved","local_position":{"x":10,"z":20}},
            {"id":"J-B","status":"approved","local_position":{"x":30,"z":40}},
        ]
        data["route_segments"][0].update({
            "from_junction_id":"J-A","to_junction_id":"J-B",
            "coordinates":[[10,20],[20,30],[30,40]],
        })
        result = analyze(data, "A", "B")
        self.assertTrue(result["junction_geometry_evaluated"])
        self.assertTrue(result["target_reachable"])
        self.assertEqual([], result["errors"])

    def test_segment_geometry_start_mismatch_is_rejected(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-AB"])])
        data["route_junctions"] = [
            {"id":"J-A","status":"approved","local_position":{"x":10,"z":20}},
            {"id":"J-B","status":"approved","local_position":{"x":30,"z":40}},
        ]
        data["route_segments"][0].update({
            "from_junction_id":"J-A","to_junction_id":"J-B",
            "coordinates":[[12,20],[30,40]],
        })
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertTrue(any("geometry start does not match junction" in e for e in result["errors"]))

    def test_segment_geometry_end_mismatch_is_rejected(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-AB"])])
        data["route_junctions"] = [
            {"id":"J-A","status":"approved","local_position":{"x":10,"z":20}},
            {"id":"J-B","status":"approved","local_position":{"x":30,"z":40}},
        ]
        data["route_segments"][0].update({
            "from_junction_id":"J-A","to_junction_id":"J-B",
            "coordinates":[[10,20],[32,40]],
        })
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertTrue(any("geometry end does not match junction" in e for e in result["errors"]))

    def test_trade_node_position_must_match_junction(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-AB"])])
        data["nodes"][0].update({"junction_id":"J-A","local_position":{"x":12,"z":20}})
        data["nodes"][1].update({"junction_id":"J-B","local_position":{"x":30,"z":40}})
        data["route_junctions"] = [
            {"id":"J-A","status":"approved","local_position":{"x":10,"z":20}},
            {"id":"J-B","status":"approved","local_position":{"x":30,"z":40}},
        ]
        data["route_segments"][0].update({
            "from_junction_id":"J-A","to_junction_id":"J-B",
            "coordinates":[[10,20],[30,40]],
        })
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertTrue(any("node A position does not match junction" in e for e in result["errors"]))

    def test_boolean_coordinate_is_rejected(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-AB"])])
        data["route_junctions"] = [
            {"id":"J-A","status":"approved","local_position":{"x":True,"z":20}},
            {"id":"J-B","status":"approved","local_position":{"x":30,"z":40}},
        ]
        data["route_segments"][0].update({
            "from_junction_id":"J-A","to_junction_id":"J-B",
            "coordinates":[[10,20],[30,40]],
        })
        result = analyze(data, "A", "B")
        self.assertTrue(any("invalid local_position" in e for e in result["errors"]))
        self.assertFalse(result["target_reachable"])

    def test_missing_junction_registry_is_not_reported_as_evaluated(self):
        result = analyze(network(["A", "B"], ["S-AB"],
                                 [edge("E-AB", "A", "B", ["S-AB"])]), "A", "B")
        self.assertFalse(result["junction_geometry_evaluated"])
        self.assertTrue(any("without route_junctions registry" in w for w in result["warnings"]))


    def test_unapproved_route_junction_blocks_segment(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-AB"])])
        data["route_junctions"] = [
            {"id":"J-A","status":"proposed","local_position":{"x":10,"z":20}},
            {"id":"J-B","status":"approved","local_position":{"x":30,"z":40}},
        ]
        data["route_segments"][0].update({
            "from_junction_id":"J-A","to_junction_id":"J-B",
            "coordinates":[[10,20],[30,40]],
        })
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertTrue(any("status must be approved" in e for e in result["errors"]))


    def test_missing_source_junction_does_not_hide_destination_mismatch(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-AB"])])
        data["nodes"][1]["junction_id"] = "J-WRONG"
        data["route_junctions"] = [
            {"id":"J-A","status":"approved","local_position":{"x":10,"z":20}},
            {"id":"J-B","status":"approved","local_position":{"x":30,"z":40}},
        ]
        data["route_segments"][0].update({
            "from_junction_id":"J-A","to_junction_id":"J-B",
            "coordinates":[[10,20],[30,40]],
        })
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertTrue(any("route end junction does not match destination node B" in e for e in result["errors"]))
        self.assertTrue(any("start endpoint-to-node junction match not evaluated" in w for w in result["warnings"]))


    def test_self_intersecting_route_segment_is_rejected(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-AB"])])
        data["route_junctions"] = [
            {"id":"J-A","status":"approved","local_position":{"x":10,"z":10}},
            {"id":"J-B","status":"approved","local_position":{"x":30,"z":10}},
        ]
        data["route_segments"][0].update({
            "from_junction_id":"J-A","to_junction_id":"J-B",
            "coordinates":[[10,10],[30,30],[10,30],[30,10]],
        })
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertTrue(any("self-intersection" in e for e in result["errors"]))

    def test_consecutive_duplicate_route_coordinates_are_rejected(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-AB"])])
        data["route_junctions"] = [
            {"id":"J-A","status":"approved","local_position":{"x":10,"z":10}},
            {"id":"J-B","status":"approved","local_position":{"x":30,"z":10}},
        ]
        data["route_segments"][0].update({
            "from_junction_id":"J-A","to_junction_id":"J-B",
            "coordinates":[[10,10],[20,10],[20,10],[30,10]],
        })
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertTrue(any("zero-length segment" in e for e in result["errors"]))


    def test_crossing_segments_without_shared_junction_are_rejected(self):
        data = network(["A", "B", "C", "D"], ["S-AB", "S-CD"], [
            edge("E-AB", "A", "B", ["S-AB"]), edge("E-CD", "C", "D", ["S-CD"])])
        junctions = [
            ("J-A", 10, 10), ("J-B", 30, 30),
            ("J-C", 10, 30), ("J-D", 30, 10),
        ]
        data["route_junctions"] = [
            {"id": jid, "status": "approved", "local_position": {"x": x, "z": z}}
            for jid, x, z in junctions
        ]
        for node, jid, x, z in zip(data["nodes"], ["J-A","J-B","J-C","J-D"], [10,30,10,30], [10,30,30,10]):
            node.update({"junction_id": jid, "local_position": {"x": x, "z": z}})
        data["route_segments"][0].update({
            "from_junction_id":"J-A","to_junction_id":"J-B",
            "coordinates":[[10,10],[30,30]],
        })
        data["route_segments"][1].update({
            "from_junction_id":"J-C","to_junction_id":"J-D",
            "coordinates":[[10,30],[30,10]],
        })
        result = analyze(data, "A", "B")
        self.assertTrue(any("S-AB" == item["left_segment_id"] and "S-CD" == item["right_segment_id"]
                            for item in result["cross_segment_intersections"]))
        self.assertTrue(any("intersect without a shared endpoint junction" in e for e in result["errors"]))

    def test_segments_meeting_at_shared_endpoint_junction_are_allowed(self):
        data = network(["A", "B", "C"], ["S-AB", "S-BC"], [
            edge("E-AB", "A", "B", ["S-AB"]), edge("E-BC", "B", "C", ["S-BC"])])
        data["route_junctions"] = [
            {"id":"J-A","status":"approved","local_position":{"x":10,"z":10}},
            {"id":"J-B","status":"approved","local_position":{"x":20,"z":20}},
            {"id":"J-C","status":"approved","local_position":{"x":30,"z":10}},
        ]
        for node, jid, x, z in zip(data["nodes"], ["J-A","J-B","J-C"], [10,20,30], [10,20,10]):
            node.update({"junction_id":jid,"local_position":{"x":x,"z":z}})
        data["route_segments"][0].update({
            "from_junction_id":"J-A","to_junction_id":"J-B","coordinates":[[10,10],[20,20]]})
        data["route_segments"][1].update({
            "from_junction_id":"J-B","to_junction_id":"J-C","coordinates":[[20,20],[30,10]]})
        result = analyze(data, "A", "C")
        self.assertEqual([], result["cross_segment_intersections"])
        self.assertTrue(result["target_reachable"])

    def test_overlapping_segments_without_shared_junction_are_rejected(self):
        data = network(["A", "B", "C", "D"], ["S-AB", "S-CD"], [
            edge("E-AB", "A", "B", ["S-AB"]), edge("E-CD", "C", "D", ["S-CD"])])
        data["route_junctions"] = [
            {"id":"J-A","status":"approved","local_position":{"x":10,"z":10}},
            {"id":"J-B","status":"approved","local_position":{"x":30,"z":10}},
            {"id":"J-C","status":"approved","local_position":{"x":15,"z":10}},
            {"id":"J-D","status":"approved","local_position":{"x":25,"z":10}},
        ]
        data["route_segments"][0].update({
            "from_junction_id":"J-A","to_junction_id":"J-B","coordinates":[[10,10],[30,10]]})
        data["route_segments"][1].update({
            "from_junction_id":"J-C","to_junction_id":"J-D","coordinates":[[15,10],[25,10]]})
        result = analyze(data, "A", "B")
        self.assertTrue(result["cross_segment_intersections"])
        self.assertTrue(any("intersect without a shared endpoint junction" in e for e in result["errors"]))


    def test_shared_junction_does_not_allow_a_second_crossing(self):
        data = network(["A", "B", "C"], ["S-AB", "S-BC"], [
            edge("E-AB", "A", "B", ["S-AB"]), edge("E-BC", "B", "C", ["S-BC"])])
        data["route_junctions"] = [
            {"id":"J-A","status":"approved","local_position":{"x":10,"z":20}},
            {"id":"J-B","status":"approved","local_position":{"x":20,"z":20}},
            {"id":"J-C","status":"approved","local_position":{"x":30,"z":10}},
        ]
        for node, jid, x, z in zip(data["nodes"], ["J-A","J-B","J-C"], [10,20,30], [20,20,10]):
            node.update({"junction_id":jid,"local_position":{"x":x,"z":z}})
        data["route_segments"][0].update({
            "from_junction_id":"J-A","to_junction_id":"J-B",
            "coordinates":[[10,20],[20,10],[20,20]],
        })
        data["route_segments"][1].update({
            "from_junction_id":"J-B","to_junction_id":"J-C",
            "coordinates":[[20,20],[10,10],[30,10]],
        })
        result = analyze(data, "A", "C")
        self.assertTrue(any("intersect without a shared endpoint junction" in e for e in result["errors"]))
        self.assertFalse(result["target_reachable"])

    def test_missing_segment_registry_is_warning_not_success(self):
        result = analyze({"nodes": [], "edges": []}, "A", "B")
        self.assertFalse(result["segment_level_evaluated"])
        self.assertTrue(result["warnings"])

    def test_target_requires_source(self):
        result = analyze(network(["A"], ["S-A"], []), target_id="A")
        self.assertTrue(any("requires source_id" in e for e in result["errors"]))


if __name__ == "__main__":
    unittest.main()
