import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from diagnostics.therian_diagnostics import (
    DiagnosticsError,
    collect_report,
    write_report,
)


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    @patch("diagnostics.therian_diagnostics._java_version", return_value={"available": False, "version_lines": []})
    def test_report_contains_minimal_host_data(self, _java):
        report = collect_report()
        self.assertEqual(report["schema_version"], 1)
        self.assertIn("logical_cpu_count", report["host"])
        self.assertNotIn("environment", report)
        self.assertNotIn("hostname", report)
        self.assertNotIn("server_storage", report)

    @patch("diagnostics.therian_diagnostics._java_version", return_value={"available": True, "version_lines": ["openjdk version 21"]})
    def test_server_storage_report_does_not_include_path(self, _java):
        server = self.root / "server"
        server.mkdir()
        report = collect_report(server)
        self.assertTrue(report["server_storage"]["directory_accessible"])
        self.assertIn("disk_free_bytes", report["server_storage"])
        self.assertNotIn(str(server), json.dumps(report))

    def test_report_file_is_exclusive(self):
        output = self.root / "report.json"
        write_report({"safe": True}, output)
        with self.assertRaises(DiagnosticsError):
            write_report({"safe": False}, output)
        self.assertTrue(json.loads(output.read_text(encoding="utf-8"))["safe"])

    def test_rejects_server_symlink(self):
        server = self.root / "server"
        server.mkdir()
        link = self.root / "server-link"
        try:
            link.symlink_to(server, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is not permitted in this environment")
        with self.assertRaises(DiagnosticsError):
            collect_report(link)


if __name__ == "__main__":
    unittest.main()
