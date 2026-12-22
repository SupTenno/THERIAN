import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "research"))
from validate_trade_connectivity import analyze


def network(node_ids, edges, node_status="approved", route_status="approved"):
    return {
        "schema_version": 1,
        "coordinate_system_id": "LOCAL_XZ_1200",
        "status": "draft",
        "nodes": [{"id": n, "type": "settlement", "status": node_status,
                   "source": {"ref": "synthetic:" + n, "confidence": "high"}}
                  for n in node_ids],
        "routes": [{"id": "ROUTE-" + str(i), "status": route_status,
                    "source": {"ref": "synthetic:route-" + str(i), "confidence": "high"}}
                   for i in range(1, 20)],
        "edges": edges,
    }


def edge(edge_id, a, b, route="ROUTE-1", status="active"):
    return {"id": edge_id, "from_node_id": a, "to_node_id": b,
            "route_refs": [route], "status": status,
            "source": {"ref": "synthetic:" + edge_id, "confidence": "high"}}


class TradeConnectivityTests(unittest.TestCase):
    def test_fully_connected_chain(self):
        result = analyze(network(["SET-A", "SET-B", "SET-C"],
                                 [edge("TRADE-1", "SET-A", "SET-B"),
                                  edge("TRADE-2", "SET-B", "SET-C")]))
        self.assertEqual(len(result["components"]), 1)
        self.assertEqual(result["critical_edges"], ["TRADE-1", "TRADE-2"])
        self.assertEqual(result["articulation_nodes"], ["SET-B"])

    def test_isolated_node(self):
        result = analyze(network(["SET-A", "SET-B", "SET-C"],
                                 [edge("TRADE-1", "SET-A", "SET-B")]))
        self.assertEqual(result["isolated_nodes"], ["SET-C"])
        self.assertEqual(len(result["components"]), 2)

    def test_two_components(self):
        result = analyze(network(["SET-A", "SET-B", "SET-C", "SET-D"],
                                 [edge("TRADE-1", "SET-A", "SET-B"),
                                  edge("TRADE-2", "SET-C", "SET-D")]))
        self.assertEqual(len(result["components"]), 2)

    def test_suspended_edge_excluded(self):
        result = analyze(network(["SET-A", "SET-B"],
                                 [edge("TRADE-1", "SET-A", "SET-B", status="suspended")]))
        self.assertEqual(result["active_edge_count"], 0)
        self.assertEqual(len(result["components"]), 2)

    def test_cycle_has_no_critical_edges(self):
        result = analyze(network(["SET-A", "SET-B", "SET-C"],
                                 [edge("TRADE-1", "SET-A", "SET-B"),
                                  edge("TRADE-2", "SET-B", "SET-C"),
                                  edge("TRADE-3", "SET-C", "SET-A")]))
        self.assertEqual(result["critical_edges"], [])
        self.assertEqual(result["articulation_nodes"], [])

    def test_node_failure_simulation(self):
        result = analyze(network(["SET-A", "SET-B", "SET-C"],
                                 [edge("TRADE-1", "SET-A", "SET-B"),
                                  edge("TRADE-2", "SET-B", "SET-C")]))
        self.assertEqual(result["node_failure_components"]["SET-B"],
                         [["SET-A"], ["SET-C"]])

    def test_unknown_endpoint_and_route(self):
        bad = edge("TRADE-1", "SET-A", "SET-MISSING", route="ROUTE-MISSING")
        result = analyze(network(["SET-A"], [bad]))
        self.assertTrue(any("unknown to_node_id" in item for item in result["errors"]))
        self.assertTrue(any("unknown route_ref" in item for item in result["errors"]))

    def test_active_edge_requires_approved_nodes_and_route(self):
        data = network(["SET-A", "SET-B"], [edge("TRADE-1", "SET-A", "SET-B")],
                       node_status="checked", route_status="checked")
        result = analyze(data)
        self.assertTrue(result["errors"])
        self.assertEqual(result["active_edge_count"], 0)

    def test_optional_document_does_not_crash(self):
        result = analyze()
        self.assertTrue(result["warnings"])
        self.assertFalse(result["errors"])

    def test_leaf_is_warning_not_error(self):
        result = analyze(network(["SET-A", "SET-B"],
                                 [edge("TRADE-1", "SET-A", "SET-B")]))
        self.assertEqual(result["dead_ends"], ["SET-A", "SET-B"])
        self.assertFalse(result["errors"])

    def test_duplicate_edge_ids_are_rejected(self):
        result = analyze(network(["SET-A", "SET-B"],
                                 [edge("TRADE-1", "SET-A", "SET-B"),
                                  edge("TRADE-1", "SET-A", "SET-B")]))
        self.assertTrue(any("duplicate edge id" in item for item in result["errors"]))

    def test_self_loop_is_rejected(self):
        result = analyze(network(["SET-A"], [edge("TRADE-1", "SET-A", "SET-A")]))
        self.assertTrue(any("self-loop" in item for item in result["errors"]))

    def test_non_string_edge_status_is_rejected_without_crash(self):
        bad_edge = edge("TRADE-1", "SET-A", "SET-B")
        bad_edge["status"] = ["active"]
        result = analyze(network(["SET-A", "SET-B"], [bad_edge]))
        self.assertTrue(any("unknown edge status" in item for item in result["errors"]))
        self.assertEqual(0, result["active_edge_count"])

    def test_unknown_edge_status_is_rejected(self):
        result = analyze(network(["SET-A", "SET-B"],
                                 [edge("TRADE-1", "SET-A", "SET-B", status="enabled")]))
        self.assertTrue(any("unknown edge status" in item for item in result["errors"]))


if __name__ == "__main__":
    unittest.main()
