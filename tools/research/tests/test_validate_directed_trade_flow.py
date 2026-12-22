import unittest

from tools.research.validate_directed_trade_flow import analyze


def network(nodes, edges):
    return {
        "nodes": [{"id": node, "status": "approved"} for node in nodes],
        "routes": [{"id": f"ROUTE-{i}", "status": "approved"} for i in range(1, 20)],
        "edges": edges,
    }


def edge(identifier, start, end, route="ROUTE-1", status="active"):
    return {"id": identifier, "from_node_id": start, "to_node_id": end,
            "route_refs": [route], "status": status}


class DirectedTradeFlowTests(unittest.TestCase):
    def test_direction_is_respected(self):
        data = network(["A", "B"], [edge("TRADE-1", "A", "B")])
        self.assertTrue(analyze(data, "A", "B")["target_reachable"])
        self.assertFalse(analyze(data, "B", "A")["target_reachable"])

    def test_directed_path_across_multiple_edges(self):
        data = network(["A", "B", "C"], [
            edge("TRADE-1", "A", "B"), edge("TRADE-2", "B", "C")])
        result = analyze(data, "A", "C")
        self.assertEqual(["A", "B", "C"], result["path"]["nodes"])
        self.assertEqual(["TRADE-1", "TRADE-2"], result["path"]["edges"])

    def test_reverse_edge_enables_reverse_flow(self):
        data = network(["A", "B"], [
            edge("TRADE-1", "A", "B"), edge("TRADE-2", "B", "A", route="ROUTE-2")])
        self.assertTrue(analyze(data, "B", "A")["target_reachable"])

    def test_suspended_edge_is_not_traversable(self):
        data = network(["A", "B"], [edge("TRADE-1", "A", "B", status="suspended")])
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertEqual(0, result["active_directed_edge_count"])

    def test_unapproved_endpoint_blocks_edge(self):
        data = network(["A", "B"], [edge("TRADE-1", "A", "B")])
        data["nodes"][1]["status"] = "checked"
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertTrue(any("not approved" in item for item in result["errors"]))

    def test_unapproved_route_blocks_edge(self):
        data = network(["A", "B"], [edge("TRADE-1", "A", "B")])
        data["routes"][0]["status"] = "draft"
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertTrue(any("not approved" in item for item in result["errors"]))

    def test_unknown_endpoint_is_error(self):
        result = analyze(network(["A"], [edge("TRADE-1", "A", "MISSING")]), "A", "A")
        self.assertTrue(any("unknown to_node_id" in item for item in result["errors"]))

    def test_duplicate_edge_id_is_error(self):
        item = edge("TRADE-1", "A", "B")
        result = analyze(network(["A", "B"], [item, dict(item)]), "A", "B")
        self.assertTrue(any("duplicate edge id" in item for item in result["errors"]))

    def test_self_loop_is_error(self):
        result = analyze(network(["A"], [edge("TRADE-1", "A", "A")]), "A", "A")
        self.assertTrue(any("self-loop" in item for item in result["errors"]))

    def test_target_requires_source(self):
        result = analyze(network(["A"], []), target_id="A")
        self.assertTrue(any("requires source_id" in item for item in result["errors"]))

    def test_non_string_edge_status_is_reported_without_crash(self):
        data = network(["A", "B"], [edge("TRADE-1", "A", "B")])
        data["edges"][0]["status"] = {"unexpected": "object"}
        result = analyze(data, "A", "B")
        self.assertTrue(any("unknown edge status" in item for item in result["errors"]))
        self.assertEqual(0, result["active_directed_edge_count"])

    def test_non_string_source_and_target_are_reported_without_crash(self):
        data = network(["A", "B"], [edge("TRADE-1", "A", "B")])
        source_result = analyze(data, ["A"], "B")
        target_result = analyze(data, "A", {"target": "B"})
        self.assertTrue(any("source_id must be a string" in item for item in source_result["errors"]))
        self.assertTrue(any("target_id must be a string" in item for item in target_result["errors"]))

    def test_two_edge_disjoint_paths_are_detected(self):
        data = network(["A", "B", "C", "D"], [
            edge("TRADE-AB", "A", "B", route="ROUTE-1"),
            edge("TRADE-BD", "B", "D", route="ROUTE-2"),
            edge("TRADE-AC", "A", "C", route="ROUTE-3"),
            edge("TRADE-CD", "C", "D", route="ROUTE-4"),
        ])
        result = analyze(data, "A", "D")
        self.assertEqual(2, result["edge_disjoint_path_count"])
        self.assertEqual(2, len(result["minimum_cut_edge_ids"]))
        self.assertEqual([], result["shared_route_refs_in_minimum_cut"])

    def test_shared_bottleneck_limits_independent_paths(self):
        data = network(["A", "X", "B", "C", "D"], [
            edge("TRADE-AX", "A", "X"),
            edge("TRADE-XB", "X", "B", route="ROUTE-2"),
            edge("TRADE-BD", "B", "D", route="ROUTE-3"),
            edge("TRADE-XC", "X", "C", route="ROUTE-4"),
            edge("TRADE-CD", "C", "D", route="ROUTE-5"),
        ])
        result = analyze(data, "A", "D")
        self.assertEqual(1, result["edge_disjoint_path_count"])
        self.assertEqual(["TRADE-AX"], result["minimum_cut_edge_ids"])

    def test_distinct_trade_edges_can_share_one_route_dependency(self):
        data = network(["A", "B", "C", "D"], [
            edge("TRADE-AB", "A", "B", route="ROUTE-1"),
            edge("TRADE-BD", "B", "D", route="ROUTE-2"),
            edge("TRADE-AC", "A", "C", route="ROUTE-1"),
            edge("TRADE-CD", "C", "D", route="ROUTE-3"),
        ])
        result = analyze(data, "A", "D")
        self.assertEqual(2, result["edge_disjoint_path_count"])
        self.assertEqual(["ROUTE-1"], result["shared_route_refs_in_minimum_cut"])


    def test_shared_physical_route_does_not_claim_route_independence(self):
        data = network(["A", "B", "C", "D"], [
            edge("TRADE-AB", "A", "B", route="ROUTE-1"),
            edge("TRADE-BD", "B", "D", route="ROUTE-2"),
            edge("TRADE-AC", "A", "C", route="ROUTE-1"),
            edge("TRADE-CD", "C", "D", route="ROUTE-3"),
        ])
        result = analyze(data, "A", "D")
        self.assertEqual(2, result["edge_disjoint_path_count"])
        self.assertEqual("trade_edge_ids_only", result["edge_disjoint_path_scope"])
        self.assertFalse(result["physical_route_independence_proven"])
        self.assertTrue(result["shared_route_dependency_detected"])
        self.assertEqual(["ROUTE-1"], result["shared_route_refs_in_minimum_cut"])
        self.assertTrue(any("do not prove independent physical routes" in item
                            for item in result["warnings"]))

    def test_independent_minimum_cut_has_no_shared_route_warning(self):
        data = network(["A", "B", "C", "D"], [
            edge("TRADE-AB", "A", "B", route="ROUTE-1"),
            edge("TRADE-BD", "B", "D", route="ROUTE-2"),
            edge("TRADE-AC", "A", "C", route="ROUTE-3"),
            edge("TRADE-CD", "C", "D", route="ROUTE-4"),
        ])
        result = analyze(data, "A", "D")
        self.assertFalse(result["physical_route_independence_proven"])
        self.assertFalse(result["shared_route_dependency_detected"])
        self.assertEqual([], result["shared_route_refs_in_minimum_cut"])

    def test_unreachable_target_has_zero_edge_disjoint_paths(self):
        data = network(["A", "B"], [])
        result = analyze(data, "A", "B")
        self.assertFalse(result["target_reachable"])
        self.assertEqual(0, result["edge_disjoint_path_count"])
        self.assertEqual([], result["minimum_cut_edge_ids"])

    def test_same_source_and_target_does_not_loop(self):
        data = network(["A"], [])
        result = analyze(data, "A", "A")
        self.assertTrue(result["target_reachable"])
        self.assertEqual(0, result["edge_disjoint_path_count"])
        self.assertFalse(result["shared_route_dependency_detected"])
        self.assertFalse(result["physical_route_independence_proven"])

    def test_missing_optional_input_is_warning(self):
        result = analyze()
        self.assertTrue(result["warnings"])
        self.assertFalse(result["errors"])


if __name__ == "__main__":
    unittest.main()
