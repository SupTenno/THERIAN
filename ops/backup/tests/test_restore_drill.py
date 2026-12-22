import tempfile
import unittest
from pathlib import Path

from ops.backup.therian_restore_drill import RestoreDrillError, prepare_staging_properties


class RestoreDrillTests(unittest.TestCase):
    def test_staging_properties_are_loopback_and_rcon_disabled(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "server.properties"
            path.write_text("server-port=25565\nonline-mode=false\n", encoding="utf-8")
            prepare_staging_properties(path, 25566)
            values = dict(
                line.split("=", 1)
                for line in path.read_text(encoding="utf-8").splitlines()
                if "=" in line
            )
            self.assertEqual(values["server-ip"], "127.0.0.1")
            self.assertEqual(values["server-port"], "25566")
            self.assertEqual(values["online-mode"], "true")
            self.assertEqual(values["enable-rcon"], "false")
            self.assertEqual(values["enable-query"], "false")
            self.assertEqual(values["enable-status"], "false")
            self.assertEqual(values["management-server-enabled"], "false")
            self.assertEqual(values["management-server-host"], "127.0.0.1")
            self.assertEqual(values["management-server-port"], "0")
            self.assertEqual(values["accept-transfers"], "false")

    def test_rejects_invalid_staging_port(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(RestoreDrillError):
                prepare_staging_properties(Path(temp) / "server.properties", 80)


if __name__ == "__main__":
    unittest.main()
