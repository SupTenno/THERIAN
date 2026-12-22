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
    def test_single_segment_failure_disconnects_only_dependent_edge(self):
        data = network(["A", "B", "C"], ["S-AB", "S-BC"], [
            edge("E-AB", "A", "B", ["S-AB"]),
            edge("E-BC", "B", "C", ["S-BC"]),
        ])
        result = analyze(data, "A", "C")
        self.assertTrue(result["target_reachable"])
        self.assertEqual(["S-AB", "S-BC"], result["critical_segments"])
        self.assertFalse(result["segment_failure_reachability"]["S-AB"])

    def test_alternative_physical_segments_preserve_reachability(self):
        data = network(["A", "B", "C", "D"], ["S-AB", "S-BD", "S-AC", "S-CD"], [
            edge("E-AB", "A", "B", ["S-AB"]), edge("E-BD", "B", "D", ["S-BD"]),
            edge("E-AC", "A", "C", ["S-AC"]), edge("E-CD", "C", "D", ["S-CD"]),
        ])
        result = analyze(data, "A", "D")
        self.assertTrue(result["target_reachable"])
        self.assertEqual([], result["critical_segments"])

    def test_shared_segment_is_detected_across_trade_edges(self):
        data = network(["A", "B", "C", "D"], ["S-SHARED", "S-BD", "S-CD"], [
            edge("E-AB", "A", "B", ["S-SHARED"]), edge("E-AC", "A", "C", ["S-SHARED"]),
            edge("E-BD", "B", "D", ["S-BD"]), edge("E-CD", "C", "D", ["S-CD"]),
        ])
        result = analyze(data, "A", "D")
        self.assertEqual({"S-SHARED": ["E-AB", "E-AC"]}, result["shared_segment_dependencies"])
        self.assertEqual(["S-SHARED"], result["critical_segments"])

    def test_inactive_edge_does_not_create_segment_dependency(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-AB"], "suspended")])
        result = analyze(data, "A", "B")
        self.assertEqual(0, result["active_trade_edge_count"])
        self.assertEqual({}, result["shared_segment_dependencies"])

    def test_active_edge_requires_segment_refs(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", [])])
        result = analyze(data, "A", "B")
        self.assertTrue(any("requires non-empty route_segment_refs" in item for item in result["errors"]))
        self.assertFalse(result["target_reachable"])

    def test_unknown_segment_ref_is_rejected(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-MISSING"])])
        result = analyze(data, "A", "B")
        self.assertTrue(any("unknown route_segment_ref" in item for item in result["errors"]))

    def test_unapproved_segment_blocks_edge(self):
        data = network(["A", "B"], ["S-AB"], [edge("E-AB", "A", "B", ["S-AB"])])
        data["route_segments"][0]["status"] = "proposed"
        result = analyze(data, "A", "B")
        self.assertTrue(any("is not approved" in item for item in result["errors"]))
        self.assertFalse(result["target_reachable"])

    def test_shared_segment_failure_does_not_claim_route_alternatives(self):
        data = network(["A", "B", "C"], ["S-AB", "S-AC"], [
            edge("E-AB", "A", "B", ["S-AB"]), edge("E-AC", "A", "C", ["S-AC"]),
        ])
        result = analyze(data, "A", "B")
        self.assertEqual(["S-AB"], result["critical_segments"])
        self.assertFalse(result["segment_failure_reachability"]["S-AB"])

    def test_missing_segment_registry_is_warning_not_success(self):
        result = analyze({"nodes": [], "edges": []}, "A", "B")
        self.assertFalse(result["segment_level_evaluated"])
        self.assertTrue(result["warnings"])

    def test_target_requires_source(self):
        data = network(["A"], ["S-A"], [])
        result = analyze(data, target_id="A")
        self.assertTrue(any("requires source_id" in item for item in result["errors"]))


if __name__ == "__main__":
    unittest.main()
