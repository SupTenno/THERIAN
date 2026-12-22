"""End-to-end acceptance fixture for offline backup and restore.

This verifies data preservation for a representative server directory. It does
not replace the runtime Paper restore drill documented in ops/RESTORE_DRILL.md.
"""
import hashlib
import os
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from therian_backup import create_backup, restore_backup, verify_archive


class RestoreAcceptanceTests(unittest.TestCase):
    def _write(self, root: Path, relative: str, payload: bytes) -> None:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)

    def _inventory(self, root: Path) -> dict[str, str]:
        result = {}
        for path in sorted(root.rglob("*")):
            if path.is_file():
                relative = path.relative_to(root).as_posix()
                result[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
        return result

    def test_representative_server_backup_restore_preserves_durable_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "paper-instance"
            source.mkdir()

            # Representative world, player, plugin and server configuration data.
            fixtures = {
                "world/level.dat": b"level metadata",
                "world/region/r.0.0.mca": b"region chunk payload",
                "world/playerdata/00000000-0000-0000-0000-000000000001.dat": b"player state",
                "world/stats/00000000-0000-0000-0000-000000000001.json": b'{"deaths":2}',
                "plugins/TherianCore/profiles/00000000-0000-0000-0000-000000000001.json": b'{"level":7}',
                "plugins/TherianCore/cache/persistent-index.dat": b"plugin-owned cache data",
                "plugins/WorldEdit/config.yml": b"limits: {}\n",
                "server.properties": b"online-mode=true\n",
                "config/paper-global.yml": b"unsupported-settings: false\n",
            }
            for relative, payload in fixtures.items():
                self._write(source, relative, payload)

            # Empty directories are part of the directory structure contract.
            (source / "plugins" / "TherianCore" / "empty-state").mkdir(parents=True)
            (source / "world" / "datapacks" / "empty-pack").mkdir(parents=True)

            # Root logs are transient; nested plugin cache is durable and retained.
            self._write(source, "logs/latest.log", b"transient log")
            expected_files = self._inventory(source)
            expected_files.pop("logs/latest.log")

            archive = root / "offline-backups" / "fixture.zip"
            manifest = create_backup(source, archive, [], server_stopped=True)
            checked = verify_archive(archive)
            self.assertEqual(checked["file_count"], len(expected_files))
            self.assertEqual(manifest["file_count"], len(expected_files))

            restored = root / "restore-target"
            restore_backup(archive, restored)

            self.assertEqual(self._inventory(restored), expected_files)
            self.assertTrue((restored / "plugins/TherianCore/empty-state").is_dir())
            self.assertTrue((restored / "world/datapacks/empty-pack").is_dir())
            self.assertFalse((restored / "logs").exists())

            # The source remains intact and was not used as the restore target.
            self.assertEqual(self._inventory(source)["world/level.dat"],
                             expected_files["world/level.dat"])
            self.assertEqual(
                (restored / "plugins/TherianCore/cache/persistent-index.dat").read_bytes(),
                b"plugin-owned cache data",
            )


if __name__ == "__main__":
    unittest.main()
