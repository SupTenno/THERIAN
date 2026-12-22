import tempfile
import unittest
from pathlib import Path

from ops.monitor.therian_monitor import (
    evaluate,
    parse_paper_metrics,
    read_new_error_count,
)


class PaperMonitorTest(unittest.TestCase):
    def test_parses_paper_tps_and_mspt_windows(self):
        metrics = parse_paper_metrics(
            "TPS from last 1m, 5m, 15m: 19.5, 19.9, 20.0",
            "MSPT from last 1m, 5m, 15m: 42.0, 37.0, 30.0",
        )
        self.assertEqual(metrics, {"tps_1m": 19.5, "mspt_1m": 42.0})

    def test_parses_native_paper_mspt_avg_min_max_windows(self):
        metrics = parse_paper_metrics(
            "TPS from last 1m, 5m, 15m: 20.0, 20.0, 20.0",
            "Server tick times (avg/min/max) from last 5s, 10s, 1m: "
            "11.0/8.0/40.0, 19.0/9.0/80.0, 52.4/40.2/611.0",
        )
        self.assertEqual(metrics, {"tps_1m": 20.0, "mspt_1m": 52.4})

    def test_parses_average_tick_compatibility_response(self):
        metrics = parse_paper_metrics(
            "TPS from last 1m, 5m, 15m: 19.0, 19.5, 20.0",
            "Average tick: 8.0ms, 9.0ms, 10.0ms. Maximum tick: 40.0ms, 50.0ms, 60.0ms",
        )
        self.assertEqual(metrics["mspt_1m"], 10.0)

    def test_thresholds_generate_alerts(self):
        alerts = evaluate(
            {"tps_1m": 15.0, "mspt_1m": 80.0},
            9000.0,
            2,
            min_tps=18.0,
            max_mspt=50.0,
            max_memory_mb=8192.0,
        )
        self.assertEqual(len(alerts), 4)

    def test_log_monitor_reads_only_new_lines(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            log = root / "latest.log"
            state = root / "state.json"
            log.write_text("old ERROR ignored on first baseline\n", encoding="utf-8")
            self.assertEqual(read_new_error_count(log, state), 0)
            with log.open("a", encoding="utf-8") as stream:
                stream.write("[Server thread/ERROR]: plugin failure\n")
                stream.write("java.lang.IllegalStateException: test\n")
                stream.write("ordinary info\n")
            self.assertEqual(read_new_error_count(log, state), 2)
            self.assertEqual(read_new_error_count(log, state), 0)


if __name__ == "__main__":
    unittest.main()
