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

    def test_missing_optional_input_is_warning(self):
        result = analyze()
        self.assertTrue(result["warnings"])
        self.assertFalse(result["errors"])


if __name__ == "__main__":
    unittest.main()
