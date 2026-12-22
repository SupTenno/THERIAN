import unittest

from ops.backup.therian_live_backup import _render_command, _wait_for_profile_barrier, LiveBackupError


class FakeRcon:
    def __init__(self, responses):
        self.responses = iter(responses)

    def command(self, command):
        return next(self.responses)


class LiveBackupTests(unittest.TestCase):
    def test_snapshot_command_uses_argument_array_and_placeholders(self):
        rendered = _render_command(
            ["btrfs", "subvolume", "snapshot", "-r", "{server_root}", "{snapshot_path}"],
            {"server_root": "/srv/paper", "snapshot_path": "/snapshots/run-1", "timestamp": "run-1"},
        )
        self.assertEqual(rendered[-2:], ["/srv/paper", "/snapshots/run-1"])

    def test_unknown_snapshot_placeholder_is_rejected(self):
        with self.assertRaises(LiveBackupError):
            _render_command(["snapshot", "{unknown}"], {})

    def test_profile_barrier_waits_for_ready_marker(self):
        _wait_for_profile_barrier(
            FakeRcon(["BACKUP_BARRIER_PENDING", "BACKUP_BARRIER_READY"]),
            "therian backup status",
            "BACKUP_BARRIER_READY",
            2,
        )

    def test_profile_barrier_failure_marker_fails_closed(self):
        with self.assertRaises(LiveBackupError):
            _wait_for_profile_barrier(
                FakeRcon(["BACKUP_BARRIER_FAILED"]),
                "therian backup status",
                "BACKUP_BARRIER_READY",
                2,
            )


if __name__ == "__main__":
    unittest.main()
