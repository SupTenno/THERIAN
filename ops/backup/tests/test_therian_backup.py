import hashlib
import io
import json
import shutil
import os
import stat
import struct
import sys
import time
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import zipfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from therian_backup import (
    BackupError,
    BackupQuarantineError,
    MANIFEST_NAME,
    create_backup,
    prune_backups,
    restore_backup,
    verify_archive,
    _safe_relative_path,
    _validate_metadata,
    _open_source_file,
    _cleanup_staging,
    _open_zip_archive,
    _read_manifest,
    _require_path_identity,
    _close_descriptors_once,
    _rename_entry_noreplace_at,
    _unlink_verified_archive_at,
)


class TherianBackupTests(unittest.TestCase):
    def test_close_descriptors_once_attempts_all_unique_descriptors(self):
        attempts = []

        def close_with_one_error(descriptor):
            attempts.append(descriptor)
            if descriptor == 10:
                raise OSError("simulated ambiguous close failure")

        with patch("therian_backup.os.close", side_effect=close_with_one_error):
            error = _close_descriptors_once((10, 11, 10, -1))

        self.assertIsInstance(error, OSError)
        self.assertEqual(attempts, [10, 11])


    def test_backup_preserves_temp_when_file_identity_is_unavailable(self):
        output = self.root / "backup.zip"
        original_mkstemp = tempfile.mkstemp
        original_fstat = os.fstat
        created = {}

        def capture_temp_file(*args, **kwargs):
            fd, name = original_mkstemp(*args, **kwargs)
            created["fd"] = fd
            created["path"] = Path(name)
            return fd, name

        def hide_temp_file_index(fd):
            info = original_fstat(fd)
            if fd == created.get("fd"):
                return SimpleNamespace(st_dev=info.st_dev, st_ino=0)
            return info

        with patch(
            "therian_backup.tempfile.mkstemp", side_effect=capture_temp_file
        ):
            with patch("therian_backup.os.fstat", side_effect=hide_temp_file_index):
                with self.assertRaisesRegex(
                    BackupError, "Не удалось определить владельца временного архива"
                ):
                    create_backup(self.source, output, [], server_stopped=True)

        self.assertFalse(output.exists())
        self.assertTrue(created["path"].is_file())
        with self.assertRaises(OSError):
            original_fstat(created["fd"])

    def test_open_source_file_preserves_primary_error_when_descriptor_close_fails(self):
        source_file = self.source / "plugins" / "config.yml"
        original_open = os.open
        original_close = os.close
        captured = {}

        def capture_open(name, flags, *args, **kwargs):
            descriptor = original_open(name, flags, *args, **kwargs)
            if name == source_file:
                captured["fd"] = descriptor
            return descriptor

        def close_then_raise(descriptor):
            original_close(descriptor)
            raise OSError("secondary close failure")

        with patch("therian_backup.os.open", side_effect=capture_open):
            with patch(
                "therian_backup.os.fdopen",
                side_effect=BackupError("primary stream conversion failure"),
            ):
                with patch("therian_backup.os.close", side_effect=close_then_raise):
                    with self.assertRaisesRegex(
                        BackupError, "primary stream conversion failure"
                    ):
                        _open_source_file(source_file)

        with self.assertRaises(OSError):
            os.fstat(captured["fd"])

    def test_open_zip_archive_preserves_primary_error_when_descriptor_close_fails(self):
        self.make_backup()
        original_open = os.open
        original_close = os.close
        captured = {}

        def capture_open(name, flags, *args, **kwargs):
            descriptor = original_open(name, flags, *args, **kwargs)
            if name == self.archive:
                captured["fd"] = descriptor
            return descriptor

        def close_then_raise(descriptor):
            original_close(descriptor)
            raise OSError("secondary close failure")

        with patch("therian_backup.os.open", side_effect=capture_open):
            with patch(
                "therian_backup.os.fdopen",
                side_effect=BackupError("primary ZIP stream conversion failure"),
            ):
                with patch("therian_backup.os.close", side_effect=close_then_raise):
                    with self.assertRaisesRegex(
                        BackupError, "primary ZIP stream conversion failure"
                    ):
                        verify_archive(self.archive)

        with self.assertRaises(OSError):
            os.fstat(captured["fd"])

    def test_path_identity_rejects_unavailable_file_index(self):
        with self.assertRaisesRegex(
            BackupError, "не предоставляет устойчивый идентификатор"
        ):
            _require_path_identity(
                SimpleNamespace(st_dev=7, st_ino=0),
                "временный ZIP-архив",
            )

    def test_path_identity_returns_device_and_file_index(self):
        self.assertEqual(
            _require_path_identity(
                SimpleNamespace(st_dev=7, st_ino=1234),
                "временный ZIP-архив",
            ),
            (7, 1234),
        )


    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "server"
        self.source.mkdir()
        (self.source / "world").mkdir()
        (self.source / "world" / "level.dat").write_bytes(b"world-state")
        (self.source / "plugins").mkdir()
        (self.source / "plugins" / "config.yml").write_text("enabled: true\n", encoding="utf-8")
        (self.source / "plugins" / "empty-data").mkdir()
        self.expected_empty_mtime = 1_700_000_000_123_456_700
        os.utime(self.source / "plugins" / "empty-data", ns=(self.expected_empty_mtime, self.expected_empty_mtime))
        self.expected_file_mtime = 1_700_000_100_123_456_700
        os.utime(self.source / "plugins" / "config.yml", ns=(self.expected_file_mtime, self.expected_file_mtime))
        if os.name == "posix":
            os.chmod(self.source / "plugins" / "config.yml", 0o640)
        (self.source / "logs").mkdir()
        (self.source / "logs" / "latest.log").write_text("transient", encoding="utf-8")
        self.expected_root_mtime = 1_700_000_200_123_456_700
        os.utime(self.source, ns=(self.expected_root_mtime, self.expected_root_mtime))
        if os.name == "posix":
            os.chmod(self.source, 0o750)
        self.archive = self.root / "backups" / "server.zip"

    def tearDown(self):
        self.temp.cleanup()

    def make_backup(self):
        return create_backup(self.source, self.archive, [], server_stopped=True)

    @unittest.skipUnless(os.name == "posix", "POSIX permission behavior is not available")
    @unittest.skipUnless(os.name == "posix", "POSIX directory descriptor cleanup")
    @unittest.skipUnless(os.name == "posix", "POSIX directory descriptors are required")
    def test_cleanup_staging_preserves_tree_when_nested_child_fd_close_fails(self):
        import therian_backup

        staging = self.root / "staging-nested-child-close-error"
        (staging / "nested").mkdir(parents=True)
        (staging / "nested" / "payload.txt").write_text(
            "keep staging for inspection", encoding="utf-8"
        )
        info = staging.lstat()
        expected = (info.st_dev, info.st_ino)
        original_open = os.open
        original_close = os.close
        captured = {}
        child_close_attempted = False

        def capture_nested_open(path, flags, *args, **kwargs):
            descriptor = original_open(path, flags, *args, **kwargs)
            if path == "nested" and kwargs.get("dir_fd") is not None:
                captured["child"] = descriptor
            return descriptor

        def fail_after_closing_nested_child(descriptor):
            nonlocal child_close_attempted
            if (
                captured
                and descriptor == captured["child"]
                and not child_close_attempted
            ):
                child_close_attempted = True
                original_close(descriptor)
                raise OSError("simulated nested staging child close failure")
            return original_close(descriptor)

        with patch("therian_backup.os.open", side_effect=capture_nested_open):
            with patch("therian_backup.os.close", side_effect=fail_after_closing_nested_child):
                with patch("therian_backup.shutil.rmtree") as rmtree:
                    # Simulate a POSIX rmtree implementation that would
                    # otherwise be eligible for fd-based recursive deletion.
                    rmtree.avoids_symlink_attacks = True
                    removed = _cleanup_staging(staging, expected)

        self.assertFalse(removed)
        self.assertTrue(child_close_attempted)
        self.assertTrue((staging / "nested" / "payload.txt").is_file())
        rmtree.assert_not_called()
        with self.assertRaises(OSError):
            os.fstat(captured["child"])

    def test_cleanup_staging_closes_parent_after_directory_fd_close_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            staging = Path(temporary) / "staging"
            staging.mkdir()
            identity_info = staging.lstat()
            expected = (identity_info.st_dev, identity_info.st_ino)
            real_close = os.close
            attempts = []

            def close_with_first_error(descriptor):
                attempts.append(descriptor)
                real_close(descriptor)
                if len(attempts) == 1:
                    raise OSError("simulated ambiguous close failure")

            with patch("therian_backup.os.close", side_effect=close_with_first_error):
                removed = _cleanup_staging(staging, expected)

            self.assertFalse(removed)
            self.assertEqual(len(attempts), 2)
            self.assertEqual(len(set(attempts)), 2)
            self.assertTrue(staging.is_dir())

    def test_cleanup_staging_does_not_mask_errors_when_fchmod_fails(self):
        staging = self.root / "staging-cleanup"
        (staging / "nested").mkdir(parents=True)
        with patch(
            "therian_backup.os.fchmod",
            side_effect=[None, PermissionError("permission reset failed")],
        ):
            _cleanup_staging(staging)
        self.assertFalse(staging.exists())

    @unittest.skipUnless(os.name == "posix", "POSIX directory-relative cleanup is required")
    def test_cleanup_staging_does_not_recurse_into_root_replaced_before_final_rmdir(self):
        staging = self.root / "staging-root-race"
        staging.mkdir()
        (staging / "owned.txt").write_text("owned", encoding="utf-8")
        info = staging.lstat()
        expected = (info.st_dev, info.st_ino)
        displaced = self.root / "displaced-staging-root"
        original_rmdir = os.rmdir
        replaced = False

        def replace_root_before_rmdir(name, *args, **kwargs):
            nonlocal replaced
            if name == staging.name and kwargs.get("dir_fd") is not None and not replaced:
                replaced = True
                staging.rename(displaced)
                staging.mkdir()
                (staging / "foreign.txt").write_text("must survive", encoding="utf-8")
            return original_rmdir(name, *args, **kwargs)

        with patch("therian_backup.os.rmdir", side_effect=replace_root_before_rmdir):
            removed = _cleanup_staging(staging, expected)

        self.assertFalse(removed)
        self.assertTrue(replaced)
        self.assertEqual((staging / "foreign.txt").read_text(encoding="utf-8"), "must survive")
        self.assertFalse((displaced / "owned.txt").exists())
        shutil.rmtree(staging)
        shutil.rmtree(displaced)

    def test_cleanup_staging_preserves_replacement_directory_present_before_cleanup(self):
        staging = self.root / "staging-replaced-before-cleanup"
        staging.mkdir()
        original = staging / "original.txt"
        original.write_text("owned staging", encoding="utf-8")
        original_info = staging.lstat()
        expected_identity = (original_info.st_dev, original_info.st_ino)

        moved = self.root / "original-staging-moved-aside"
        staging.rename(moved)
        staging.mkdir()
        replacement = staging / "replacement.txt"
        replacement.write_text("foreign directory", encoding="utf-8")

        self.assertFalse(_cleanup_staging(staging, expected_identity))

        self.assertEqual(replacement.read_text(encoding="utf-8"), "foreign directory")
        self.assertEqual(original.read_text(encoding="utf-8"), "owned staging")
        shutil.rmtree(staging)
        shutil.rmtree(moved)

    @unittest.skipUnless(os.name == "posix", "POSIX directory descriptor cleanup")
    def test_cleanup_staging_preserves_tree_when_preflight_cannot_open_child(self):
        staging = self.root / "staging-preflight-open-error"
        (staging / "nested").mkdir(parents=True)
        payload = staging / "nested" / "payload.txt"
        payload.write_text("must remain", encoding="utf-8")
        original_open = os.open

        def fail_nested_open(name, flags, *args, **kwargs):
            if name == "nested" and kwargs.get("dir_fd") is not None:
                raise OSError("simulated preflight open failure")
            return original_open(name, flags, *args, **kwargs)

        with patch("therian_backup.os.open", side_effect=fail_nested_open):
            self.assertFalse(_cleanup_staging(staging))

        self.assertEqual(payload.read_text(encoding="utf-8"), "must remain")
        self.assertTrue(staging.is_dir())
        shutil.rmtree(staging)

    @unittest.skipIf(os.name == "posix", "POSIX cleanup uses descriptor-relative traversal")
    def test_cleanup_staging_refuses_recursive_delete_without_symlink_attack_protection(self):
        staging = self.root / "staging-unsafe-rmtree"
        (staging / "nested").mkdir(parents=True)
        (staging / "nested" / "keep.txt").write_text("keep", encoding="utf-8")

        with patch.object(
            shutil.rmtree, "avoids_symlink_attacks", False, create=True
        ):
            self.assertFalse(_cleanup_staging(staging))

        self.assertTrue(staging.is_dir())
        self.assertEqual(
            (staging / "nested" / "keep.txt").read_text(encoding="utf-8"),
            "keep",
        )
        shutil.rmtree(staging)

    def test_cleanup_staging_preserves_replacement_regular_file(self):
        staging = self.root / "staging-replaced-file"
        staging.write_text("replacement data", encoding="utf-8")

        self.assertFalse(_cleanup_staging(staging))

        self.assertTrue(staging.is_file())
        self.assertEqual(staging.read_text(encoding="utf-8"), "replacement data")

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor cleanup is not available")
    def test_cleanup_staging_preserves_replacement_directory(self):
        import therian_backup

        staging = self.root / "staging-replaced-directory"
        staging.mkdir()
        (staging / "original.txt").write_text("original", encoding="utf-8")
        moved = self.root / "staging-original-directory"
        original_helper = therian_backup._make_staging_tree_writable
        replacement_created = False

        def replace_staging_after_open(directory_fd):
            nonlocal replacement_created
            if not replacement_created:
                replacement_created = True
                staging.rename(moved)
                staging.mkdir()
                (staging / "replacement.txt").write_text("replacement", encoding="utf-8")
            return original_helper(directory_fd)

        with patch(
            "therian_backup._make_staging_tree_writable",
            side_effect=replace_staging_after_open,
        ):
            self.assertFalse(_cleanup_staging(staging))

        self.assertTrue((moved / "original.txt").is_file())
        self.assertEqual((staging / "replacement.txt").read_text(encoding="utf-8"), "replacement")

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor cleanup is not available")
    def test_cleanup_staging_preserves_regular_file_replaced_during_permission_reset(self):
        import therian_backup

        staging = self.root / "staging-replaced-by-file"
        staging.mkdir()
        moved = self.root / "staging-before-file-replacement"
        original_helper = therian_backup._make_staging_tree_writable
        replaced = False

        def replace_staging_with_file(directory_fd):
            nonlocal replaced
            if not replaced:
                replaced = True
                staging.rename(moved)
                staging.write_text("replacement data", encoding="utf-8")
            return original_helper(directory_fd)

        with patch(
            "therian_backup._make_staging_tree_writable",
            side_effect=replace_staging_with_file,
        ):
            self.assertFalse(_cleanup_staging(staging))

        self.assertTrue(moved.is_dir())
        self.assertEqual(staging.read_text(encoding="utf-8"), "replacement data")

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor cleanup is not available")
    def test_cleanup_staging_unlinks_symlink_replaced_during_permission_reset(self):
        import therian_backup

        staging = self.root / "staging-replaced-link"
        staging.mkdir()
        external = self.root / "external-replaced-link-target"
        external.mkdir()
        payload = external / "keep.txt"
        payload.write_text("keep", encoding="utf-8")
        moved = self.root / "staging-before-link-replacement"
        original_helper = therian_backup._make_staging_tree_writable
        replaced = False

        def replace_staging_with_link(directory_fd):
            nonlocal replaced
            if not replaced:
                replaced = True
                staging.rename(moved)
                staging.symlink_to(external, target_is_directory=True)
            return original_helper(directory_fd)

        with patch(
            "therian_backup._make_staging_tree_writable",
            side_effect=replace_staging_with_link,
        ):
            self.assertTrue(_cleanup_staging(staging))

        self.assertFalse(os.path.lexists(staging))
        self.assertTrue(moved.is_dir())
        self.assertEqual(payload.read_text(encoding="utf-8"), "keep")

    def test_cleanup_staging_unlinks_symlink_without_changing_target(self):
        external = self.root / "external-staging-target"
        external.mkdir()
        payload = external / "keep.txt"
        payload.write_text("keep", encoding="utf-8")
        os.chmod(external, 0o500)
        original_mode = stat.S_IMODE(external.stat().st_mode)
        staging_link = self.root / "staging-link"
        try:
            staging_link.symlink_to(external, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlink creation is not permitted in this environment")

        self.assertTrue(_cleanup_staging(staging_link))

        self.assertFalse(os.path.lexists(staging_link))
        self.assertEqual(stat.S_IMODE(external.stat().st_mode), original_mode)
        self.assertEqual(payload.read_text(encoding="utf-8"), "keep")
        os.chmod(external, 0o700)

    @unittest.skipUnless(os.name == "posix", "POSIX permission behavior is not available")
    def test_cleanup_staging_does_not_follow_nested_symlink(self):
        staging = self.root / "staging-with-link"
        staging.mkdir()
        external = self.root / "external-nested-target"
        external.mkdir()
        payload = external / "keep.txt"
        payload.write_text("keep", encoding="utf-8")
        os.chmod(external, 0o500)
        original_mode = stat.S_IMODE(external.stat().st_mode)
        try:
            (staging / "linked").symlink_to(external, target_is_directory=True)
        except (OSError, NotImplementedError):
            os.chmod(external, 0o700)
            self.skipTest("Directory symlink creation is not permitted in this environment")

        self.assertTrue(_cleanup_staging(staging))

        self.assertFalse(os.path.lexists(staging))
        self.assertEqual(stat.S_IMODE(external.stat().st_mode), original_mode)
        self.assertEqual(payload.read_text(encoding="utf-8"), "keep")
        os.chmod(external, 0o700)

    def test_cleanup_staging_unlinks_dangling_symlink(self):
        staging_link = self.root / "dangling-staging-link"
        try:
            staging_link.symlink_to(self.root / "missing-staging-target")
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is not permitted in this environment")

        self.assertTrue(_cleanup_staging(staging_link))
        self.assertFalse(os.path.lexists(staging_link))

    def test_backup_fails_closed_on_windows_without_handle_relative_publication(self):
        output_parent = self.root / "windows-backup-output"
        output = output_parent / "server.zip"
        with patch("therian_backup.sys.platform", "win32"):
            with self.assertRaisesRegex(BackupError, "handle-relative"):
                create_backup(self.source, output, [], server_stopped=True)
        self.assertFalse(output_parent.exists())
        self.assertFalse(output.exists())

    @unittest.skipUnless(os.name == "posix", "Descriptor-relative publication requires POSIX")
    def test_backup_publication_stays_in_open_parent_when_path_is_replaced(self):
        original_link = os.link
        displaced_parent = self.root / "displaced-backup-parent"
        replacement_parent = self.archive.parent

        def replace_parent_before_link(src, dst, **kwargs):
            self.assertIn("src_dir_fd", kwargs)
            self.assertIn("dst_dir_fd", kwargs)
            replacement_parent.rename(displaced_parent)
            replacement_parent.mkdir()
            return original_link(src, dst, **kwargs)

        with patch("therian_backup.os.link", side_effect=replace_parent_before_link):
            create_backup(self.source, self.archive, [], server_stopped=True)

        published_in_original = displaced_parent / self.archive.name
        self.assertTrue(published_in_original.is_file())
        self.assertEqual(verify_archive(published_in_original)["file_count"], 2)
        self.assertFalse(self.archive.exists())
        self.assertEqual(list(displaced_parent.glob(f".{self.archive.name}.*.tmp")), [])
        published_in_original.unlink()
        shutil.rmtree(displaced_parent)
        shutil.rmtree(replacement_parent)

    def test_requires_explicit_stopped_confirmation(self):
        with self.assertRaises(BackupError):
            create_backup(self.source, self.archive, [], server_stopped=False)

    def test_open_source_file_rejects_symlink(self):
        target = self.source / "world" / "level.dat"
        link = self.source / "world" / "level-link.dat"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is not permitted in this environment")
        with self.assertRaises(BackupError):
            _open_source_file(link)

    @unittest.skipUnless(os.name == "posix", "Replacing an open temporary file requires POSIX semantics")
    def test_backup_writes_through_mkstemp_descriptor_when_temp_path_is_replaced(self):
        import therian_backup

        original_zipfile = therian_backup.zipfile.ZipFile
        displaced = self.root / "displaced-original-temporary.zip"
        replacement_path = None
        replacement_payload = b"foreign replacement must remain untouched"

        def replace_temp_before_zip_write(target, *args, **kwargs):
            nonlocal replacement_path
            mode = args[0] if args else kwargs.get("mode", "r")
            if mode == "w":
                self.assertTrue(hasattr(target, "fileno"))
                temporary_paths = list(self.archive.parent.glob(f".{self.archive.name}.*.tmp"))
                self.assertEqual(len(temporary_paths), 1)
                replacement_path = temporary_paths[0]
                replacement_path.rename(displaced)
                replacement_path.write_bytes(replacement_payload)
            return original_zipfile(target, *args, **kwargs)

        with patch("therian_backup.zipfile.ZipFile", side_effect=replace_temp_before_zip_write):
            with self.assertRaisesRegex(BackupError, "временный архив не удалось удалить"):
                self.make_backup()

        self.assertIsNotNone(replacement_path)
        self.assertEqual(replacement_path.read_bytes(), replacement_payload)
        self.assertEqual(verify_archive(displaced)["file_count"], 2)
        self.assertFalse(self.archive.exists())
        replacement_path.unlink()
        displaced.unlink()

    @unittest.skipUnless(os.name == "posix", "POSIX mode assertions are not available")
    def test_backup_rejects_temp_replacement_before_hard_link_without_chmod(self):
        import therian_backup

        original_identity_check = therian_backup._verify_temporary_archive_identity
        displaced = self.root / "verified-temporary-archive-before-mode-change.zip"
        replacement_payload = b"foreign file whose mode must not be changed"
        identity_checks = 0

        def replace_after_last_prepublication_identity_check(path, expected):
            nonlocal identity_checks
            original_identity_check(path, expected)
            identity_checks += 1
            if identity_checks == 3:
                path.rename(displaced)
                path.write_bytes(replacement_payload)
                os.chmod(path, 0o644)

        with patch(
            "therian_backup._verify_temporary_archive_identity",
            side_effect=replace_after_last_prepublication_identity_check,
        ):
            with self.assertRaisesRegex(
                BackupError, "не ссылается на проверенный временный ZIP"
            ):
                self.make_backup()

        self.assertEqual(identity_checks, 3)
        self.assertFalse(self.archive.exists())
        temporary = next(self.archive.parent.glob(f".{self.archive.name}.*.tmp"))
        self.assertEqual(temporary.read_bytes(), replacement_payload)
        self.assertEqual(stat.S_IMODE(temporary.stat().st_mode), 0o644)
        self.assertEqual(verify_archive(displaced)["file_count"], 2)
        temporary.unlink()
        displaced.unlink()

    def test_backup_refuses_temporary_archive_replaced_during_verification(self):
        import therian_backup

        original_verify = therian_backup.verify_archive
        displaced = self.root / "displaced-original-temporary.zip"

        def replace_temp_before_verifying(path):
            path.rename(displaced)
            shutil.copy2(displaced, path)
            return original_verify(path)

        with patch("therian_backup.verify_archive", side_effect=replace_temp_before_verifying):
            with self.assertRaisesRegex(BackupError, "временный архив не удалось удалить"):
                self.make_backup()

        self.assertFalse(self.archive.exists())
        leftovers = list(self.archive.parent.glob(f".{self.archive.name}.*.tmp"))
        self.assertEqual(len(leftovers), 1)
        self.assertEqual(verify_archive(leftovers[0])["file_count"], 2)
        self.assertTrue(displaced.is_file())
        leftovers[0].unlink()
        displaced.unlink()

    def test_backup_preserves_replacement_of_temporary_archive_during_failure(self):
        import therian_backup

        displaced = self.root / "original-owned-temporary-archive.tmp"

        def replace_temp_then_fail(path):
            path.rename(displaced)
            path.write_text("foreign replacement", encoding="utf-8")
            raise BackupError("simulated verification failure after replacement")

        with patch("therian_backup.verify_archive", side_effect=replace_temp_then_fail):
            with self.assertRaisesRegex(BackupError, "посторонний объект оставлен без изменений"):
                self.make_backup()

        leftovers = list(self.archive.parent.glob(f".{self.archive.name}.*.tmp"))
        self.assertEqual(len(leftovers), 1)
        self.assertEqual(leftovers[0].read_text(encoding="utf-8"), "foreign replacement")
        self.assertTrue(displaced.is_file())
        self.assertFalse(self.archive.exists())
        leftovers[0].unlink()
        displaced.unlink()

    def test_backup_reports_temp_archive_when_cleanup_fails_before_publish(self):
        original_unlink = Path.unlink

        def fail_temp_cleanup(path, *args, **kwargs):
            if path.parent == self.archive.parent and path.name.startswith(f".{self.archive.name}.") and path.suffix == ".tmp":
                raise PermissionError("simulated temporary archive cleanup failure")
            return original_unlink(path, *args, **kwargs)

        with patch("therian_backup.verify_archive", side_effect=BackupError("simulated archive verification failure")):
            with patch.object(Path, "unlink", autospec=True, side_effect=fail_temp_cleanup):
                with self.assertRaisesRegex(BackupError, "Резервная копия не опубликована") as raised:
                    self.make_backup()

        self.assertIn("simulated archive verification failure", str(raised.exception))
        leftovers = list(self.archive.parent.glob(f".{self.archive.name}.*.tmp"))
        self.assertEqual(len(leftovers), 1)
        self.assertFalse(self.archive.exists())
        original_unlink(leftovers[0])

    def test_backup_closes_temp_descriptor_when_identity_check_fails(self):
        original_mkstemp = tempfile.mkstemp
        original_fstat = os.fstat
        temporary_descriptors = []

        def capture_temp_descriptor(*args, **kwargs):
            fd, name = original_mkstemp(*args, **kwargs)
            temporary_descriptors.append(fd)
            return fd, name

        def fail_temp_identity(fd):
            if fd in temporary_descriptors:
                raise OSError("simulated temporary archive fstat failure")
            return original_fstat(fd)

        with patch("therian_backup.tempfile.mkstemp", side_effect=capture_temp_descriptor):
            with patch("therian_backup.os.fstat", side_effect=fail_temp_identity):
                with self.assertRaisesRegex(
                    BackupError, "Не удалось определить владельца временного архива"
                ) as raised:
                    self.make_backup()

        self.assertIn(".tmp", str(raised.exception))
        self.assertFalse(self.archive.exists())
        self.assertEqual(len(temporary_descriptors), 1)
        with self.assertRaises(OSError):
            os.fstat(temporary_descriptors[0])
        leftovers = list(self.archive.parent.glob(f".{self.archive.name}.*.tmp"))
        self.assertEqual(len(leftovers), 1)
        self.assertTrue(leftovers[0].is_file())
        leftovers[0].unlink()

    def test_backup_cleans_temporary_archive_when_interrupted(self):
        with patch("therian_backup.verify_archive", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.make_backup()

        self.assertFalse(self.archive.exists())
        self.assertEqual(
            list(self.archive.parent.glob(f".{self.archive.name}.*.tmp")),
            [],
        )

    def test_backup_does_not_publish_if_zip_finalization_fails(self):
        original_close = zipfile.ZipFile.close
        failed = False

        def close_then_fail_writer(archive):
            nonlocal failed
            original_close(archive)
            if archive.mode == "w" and not failed:
                failed = True
                raise OSError("simulated ZIP finalization failure")

        with patch.object(zipfile.ZipFile, "close", autospec=True, side_effect=close_then_fail_writer):
            with self.assertRaisesRegex(OSError, "simulated ZIP finalization failure"):
                self.make_backup()

        self.assertTrue(failed)
        self.assertFalse(self.archive.exists())
        self.assertEqual(
            list(self.archive.parent.glob(f".{self.archive.name}.*.tmp")),
            [],
        )

    def test_backup_reports_published_archive_if_interrupted_after_link(self):
        original_link = os.link

        def link_then_interrupt(source, destination):
            original_link(source, destination)
            raise KeyboardInterrupt("simulated interruption after publication")

        with patch("therian_backup.os.link", side_effect=link_then_interrupt):
            with self.assertRaisesRegex(
                BackupError, "Резервная копия создана и проверена"
            ) as raised:
                self.make_backup()

        self.assertIn("simulated interruption after publication", str(raised.exception))
        self.assertTrue(self.archive.is_file())
        self.assertEqual(verify_archive(self.archive)["file_count"], 2)
        self.assertEqual(
            list(self.archive.parent.glob(f".{self.archive.name}.*.tmp")),
            [],
        )

    def test_backup_refuses_temp_path_replaced_immediately_before_hard_link(self):
        original_link = os.link
        displaced = self.root / "verified-temp-archive-displaced.zip"

        def replace_temp_before_link(source, destination):
            source_path = Path(source)
            source_path.rename(displaced)
            source_path.write_bytes(b"foreign replacement")
            original_link(source_path, destination)

        with patch("therian_backup.os.link", side_effect=replace_temp_before_link):
            with self.assertRaisesRegex(
                BackupError, "не ссылается на проверенный временный ZIP"
            ) as raised:
                self.make_backup()

        self.assertIn("Не используйте этот файл", str(raised.exception))
        self.assertTrue(self.archive.is_file())
        self.assertEqual(self.archive.read_bytes(), b"foreign replacement")
        self.assertTrue(displaced.is_file())
        self.assertTrue(list(self.archive.parent.glob(f".{self.archive.name}.*.tmp")))
        self.archive.unlink()
        next(self.archive.parent.glob(f".{self.archive.name}.*.tmp")).unlink()
        displaced.unlink()

    def test_backup_does_not_publish_when_archive_file_fsync_fails(self):
        with patch(
            "therian_backup.os.fsync",
            side_effect=OSError("simulated backup file fsync failure"),
        ):
            with self.assertRaisesRegex(OSError, "simulated backup file fsync failure"):
                self.make_backup()

        self.assertFalse(self.archive.exists())
        self.assertEqual(
            list(self.archive.parent.glob(f".{self.archive.name}.*.tmp")),
            [],
        )

    @unittest.skipUnless(os.name == "posix", "POSIX directory fsync is required")
    def test_backup_keeps_temp_link_when_parent_directory_fsync_fails(self):
        import therian_backup

        original_fsync = os.fsync

        def fail_only_directory_fsync(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError("simulated backup parent directory fsync failure")
            return original_fsync(fd)

        with patch("therian_backup.os.fsync", side_effect=fail_only_directory_fsync):
            with self.assertRaisesRegex(
                BackupError, "сохранение записи каталога не подтверждено"
            ) as raised:
                self.make_backup()

        self.assertIn("simulated backup parent directory fsync failure", str(raised.exception))
        self.assertTrue(self.archive.is_file())
        self.assertEqual(verify_archive(self.archive)["file_count"], 2)
        temporary = next(self.archive.parent.glob(f".{self.archive.name}.*.tmp"))
        self.assertEqual(temporary.stat().st_ino, self.archive.stat().st_ino)
        self.archive.unlink()
        temporary.unlink()

    @unittest.skipUnless(os.name == "posix", "POSIX directory descriptor behavior is required")
    def test_backup_closes_parent_directory_fd_when_fstat_fails(self):
        original_open = os.open
        original_fstat = os.fstat
        parent_descriptors = set()

        def capture_parent_descriptor(path, flags, *args, **kwargs):
            descriptor = original_open(path, flags, *args, **kwargs)
            if path == ".." and kwargs.get("dir_fd") is not None:
                parent_descriptors.add(descriptor)
            return descriptor

        def fail_parent_fstat(descriptor):
            if descriptor in parent_descriptors:
                raise OSError("simulated parent directory fstat failure")
            return original_fstat(descriptor)

        with patch("therian_backup.os.open", side_effect=capture_parent_descriptor):
            with patch("therian_backup.os.fstat", side_effect=fail_parent_fstat):
                with self.assertRaisesRegex(
                    BackupError, "Не удалось синхронизировать каталог публикации"
                ):
                    self.make_backup()

        self.assertEqual(len(parent_descriptors), 1)
        for descriptor in parent_descriptors:
            with self.assertRaises(OSError):
                original_fstat(descriptor)

        # Publication happened before directory fsync failed; preserve and
        # explicitly remove both hard links after asserting descriptor closure.
        self.assertTrue(self.archive.is_file())
        temporary = next(self.archive.parent.glob(f".{self.archive.name}.*.tmp"))
        self.assertEqual(temporary.stat().st_ino, self.archive.stat().st_ino)
        self.archive.unlink()
        temporary.unlink()

    @unittest.skipUnless(os.name == "posix", "POSIX directory descriptor behavior is required")
    def test_backup_parent_fsync_does_not_retry_close_after_close_error(self):
        import therian_backup

        root_info = Path("/").stat()
        original_open = os.open
        original_close = os.close
        parent_descriptors = set()
        close_attempts = {}

        def capture_parent_descriptor(path, flags, *args, **kwargs):
            descriptor = original_open(path, flags, *args, **kwargs)
            if path == ".." and kwargs.get("dir_fd") is not None:
                parent_descriptors.add(descriptor)
            return descriptor

        def close_then_report_error(descriptor):
            if descriptor in parent_descriptors:
                close_attempts[descriptor] = close_attempts.get(descriptor, 0) + 1
                original_close(descriptor)
                raise OSError("simulated ambiguous close failure")
            original_close(descriptor)

        with patch("therian_backup.os.open", side_effect=capture_parent_descriptor):
            with patch("therian_backup.os.close", side_effect=close_then_report_error):
                with patch("therian_backup.os.fsync"):
                    with self.assertRaisesRegex(
                        BackupError, "Не удалось синхронизировать каталог публикации"
                    ):
                        therian_backup._fsync_parent_directory(
                            Path("/"), (root_info.st_dev, root_info.st_ino)
                        )

        self.assertEqual(len(parent_descriptors), 1)
        self.assertEqual(close_attempts, {next(iter(parent_descriptors)): 1})

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative publication is required")
    def test_backup_rejects_same_inode_temp_mutation_at_link_boundary(self):
        import therian_backup

        original_check = therian_backup._verify_directory_entry_identity
        check_calls = 0

        def mutate_after_final_entry_check(name, directory_fd, expected_identity, description):
            nonlocal check_calls
            result = original_check(name, directory_fd, expected_identity, description)
            check_calls += 1
            if check_calls == 3:
                descriptor = os.open(name, os.O_WRONLY, dir_fd=directory_fd)
                try:
                    os.pwrite(descriptor, b"X", 0)
                finally:
                    os.close(descriptor)
            return result

        with patch(
            "therian_backup._verify_directory_entry_identity",
            side_effect=mutate_after_final_entry_check,
        ):
            with self.assertRaisesRegex(
                BackupError, "Конечный путь архива опубликован"
            ):
                self.make_backup()

        self.assertTrue(self.archive.is_file())
        with self.assertRaises(BackupError):
            verify_archive(self.archive)
        leftovers = list(self.archive.parent.glob(f".{self.archive.name}.*.tmp"))
        self.assertEqual(len(leftovers), 1)
        leftovers[0].unlink()

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative publication is required")
    def test_backup_preserves_replacement_of_temporary_link_before_quarantine(self):
        replacement_payload = b"foreign temporary replacement must survive"
        replacement = self.archive.parent / "replacement-temporary-payload.tmp"
        replacement.write_bytes(replacement_payload)
        original_rename = _rename_entry_noreplace_at
        replaced = False

        def replace_before_temp_quarantine(source_name, destination_name, directory_fd):
            nonlocal replaced
            if (
                source_name.startswith(f".{self.archive.name}.")
                and source_name.endswith(".tmp")
                and not replaced
            ):
                replaced = True
                os.replace(replacement, self.archive.parent / source_name)
            return original_rename(source_name, destination_name, directory_fd)

        with patch(
            "therian_backup._rename_entry_noreplace_at",
            side_effect=replace_before_temp_quarantine,
        ):
            with self.assertRaisesRegex(
                BackupError, "Резервная копия создана и проверена"
            ):
                self.make_backup()

        self.assertTrue(replaced)
        self.assertTrue(self.archive.is_file())
        self.assertEqual(verify_archive(self.archive)["file_count"], 2)
        temporary = next(self.archive.parent.glob(f".{self.archive.name}.*.tmp"))
        self.assertEqual(temporary.read_bytes(), replacement_payload)
        temporary.unlink()

    def test_backup_reports_published_archive_if_temp_cleanup_fails(self):
        original_unlink = os.unlink

        def fail_temp_cleanup(name, *args, **kwargs):
            if isinstance(name, str) and name.startswith(".therian-prune-"):
                raise PermissionError("simulated temporary link cleanup failure")
            return original_unlink(name, *args, **kwargs)

        with patch("therian_backup.os.unlink", side_effect=fail_temp_cleanup):
            with self.assertRaisesRegex(BackupError, "Резервная копия создана и проверена"):
                self.make_backup()

        self.assertTrue(self.archive.is_file())
        self.assertEqual(verify_archive(self.archive)["file_count"], 2)
        leftovers = list(self.archive.parent.glob(f".{self.archive.name}.*.tmp"))
        self.assertEqual(len(leftovers), 1)
        original_unlink(leftovers[0])

    @unittest.skipUnless(os.name == "posix", "POSIX directory descriptors are required")
    def test_source_file_preserves_fstat_error_when_child_close_fails(self):
        import therian_backup

        source_info = self.source.stat()
        plugins_info = (self.source / "plugins").stat()
        file_info = (self.source / "plugins" / "config.yml").stat()
        original_open = os.open
        original_fstat = os.fstat
        original_close = os.close
        descriptors = {}

        def capture_open(name, flags, *args, **kwargs):
            descriptor = original_open(name, flags, *args, **kwargs)
            if Path(name) == self.source and kwargs.get("dir_fd") is None:
                descriptors["root"] = descriptor
            elif name == "plugins":
                descriptors["child"] = descriptor
            return descriptor

        def fail_child_fstat(descriptor):
            if descriptor == descriptors.get("child"):
                raise OSError("primary source-file child fstat failure")
            return original_fstat(descriptor)

        def close_child_then_fail(descriptor):
            original_close(descriptor)
            if descriptor == descriptors.get("child"):
                raise OSError("secondary source-file child close failure")

        with patch("therian_backup.os.open", side_effect=capture_open):
            with patch("therian_backup.os.fstat", side_effect=fail_child_fstat):
                with patch("therian_backup.os.close", side_effect=close_child_then_fail):
                    with self.assertRaisesRegex(
                        BackupError, "primary source-file child fstat failure"
                    ):
                        therian_backup._open_source_file_from_root(
                            self.source,
                            (source_info.st_dev, source_info.st_ino),
                            "plugins/config.yml",
                            {"plugins": (plugins_info.st_dev, plugins_info.st_ino)},
                            (
                                file_info.st_dev,
                                file_info.st_ino,
                                file_info.st_size,
                                file_info.st_mtime_ns,
                                file_info.st_ctime_ns,
                            ),
                        )

        self.assertEqual(set(descriptors), {"root", "child"})
        for descriptor in descriptors.values():
            with self.assertRaises(OSError):
                original_fstat(descriptor)

    @unittest.skipUnless(os.name == "posix", "POSIX directory descriptors are required")
    def test_source_directory_preserves_fstat_error_when_child_close_fails(self):
        import therian_backup

        source = self.root / "source-child-fstat-close-error"
        (source / "child").mkdir(parents=True)
        source_info = source.stat()
        original_open = os.open
        original_fstat = os.fstat
        original_close = os.close
        descriptors = {}

        def capture_open(name, flags, *args, **kwargs):
            descriptor = original_open(name, flags, *args, **kwargs)
            if Path(name) == source and kwargs.get("dir_fd") is None:
                descriptors["root"] = descriptor
            elif name == "child":
                descriptors["child"] = descriptor
            return descriptor

        def fail_child_fstat(descriptor):
            if descriptor == descriptors.get("child"):
                raise OSError("primary child fstat failure")
            return original_fstat(descriptor)

        def close_child_then_fail(descriptor):
            original_close(descriptor)
            if descriptor == descriptors.get("child"):
                raise OSError("secondary child close failure")

        with patch("therian_backup.os.open", side_effect=capture_open):
            with patch("therian_backup.os.fstat", side_effect=fail_child_fstat):
                with patch("therian_backup.os.close", side_effect=close_child_then_fail):
                    with self.assertRaisesRegex(
                        BackupError, "primary child fstat failure"
                    ):
                        therian_backup._source_directory_info_from_root(
                            source,
                            (source_info.st_dev, source_info.st_ino),
                            "child",
                            {"child": (
                                (source / "child").stat().st_dev,
                                (source / "child").stat().st_ino,
                            )},
                        )

        self.assertEqual(set(descriptors), {"root", "child"})
        for descriptor in descriptors.values():
            with self.assertRaises(OSError):
                original_fstat(descriptor)

    @unittest.skipUnless(os.name == "posix", "POSIX directory descriptors are required")
    def test_source_directory_cleanup_attempts_root_close_after_child_close_error(self):
        import therian_backup

        source = self.root / "source-close-error"
        (source / "a" / "b").mkdir(parents=True)
        source_info = source.stat()
        a_info = (source / "a").stat()
        b_info = (source / "a" / "b").stat()
        original_open = os.open
        original_close = os.close
        original_fstat = os.fstat
        descriptors = {}
        close_attempts = []

        def capture_open(path, flags, *args, **kwargs):
            descriptor = original_open(path, flags, *args, **kwargs)
            parent_fd = kwargs.get("dir_fd")
            if Path(path) == source and parent_fd is None:
                descriptors["root"] = descriptor
            elif path == "a" and parent_fd == descriptors.get("root"):
                descriptors["a"] = descriptor
            elif path == "b" and parent_fd == descriptors.get("a"):
                descriptors["b"] = descriptor
            return descriptor

        def close_child_then_report_error(descriptor):
            close_attempts.append(descriptor)
            original_close(descriptor)
            if descriptor == descriptors.get("b"):
                raise OSError("simulated source child descriptor close failure")

        directory_identities = {
            "a": (a_info.st_dev, a_info.st_ino),
            "a/b": (b_info.st_dev, b_info.st_ino),
        }
        with patch("therian_backup.os.open", side_effect=capture_open):
            with patch("therian_backup.os.close", side_effect=close_child_then_report_error):
                with self.assertRaisesRegex(
                    BackupError, "Не удалось закрыть дескрипторы исходного каталога"
                ):
                    therian_backup._source_directory_info_from_root(
                        source,
                        (source_info.st_dev, source_info.st_ino),
                        "a/b",
                        directory_identities,
                    )

        self.assertEqual(set(descriptors), {"root", "a", "b"})
        self.assertEqual(close_attempts.count(descriptors["a"]), 1)
        self.assertEqual(close_attempts.count(descriptors["b"]), 1)
        self.assertEqual(close_attempts.count(descriptors["root"]), 1)
        for key in ("root", "a", "b"):
            with self.subTest(descriptor=key), self.assertRaises(OSError):
                original_fstat(descriptors[key])

    @unittest.skipUnless(os.name == "posix", "POSIX directory-relative source I/O is required")
    def test_backup_does_not_open_file_through_nested_symlink_swapped_after_walk(self):
        import therian_backup

        world = self.source / "world"
        external = self.root / "external-source-world"
        external.mkdir()
        outside_file = external / "outside.dat"
        outside_file.write_bytes(b"outside source data")
        moved_world = self.root / "original-source-world"
        original_open = os.open
        world_open_count = 0
        replaced = False

        def replace_world_before_open(path, flags, *args, **kwargs):
            nonlocal world_open_count, replaced
            if path == "world" and kwargs.get("dir_fd") is not None:
                world_open_count += 1
                # First open reads directory metadata; replace on the second,
                # when the file-reading path descends into world/ again.
                if world_open_count == 2 and not replaced:
                    replaced = True
                    world.rename(moved_world)
                    world.symlink_to(external, target_is_directory=True)
            return original_open(path, flags, *args, **kwargs)

        with patch("therian_backup.os.open", side_effect=replace_world_before_open):
            with self.assertRaisesRegex(BackupError, "Не удалось безопасно пройти исходный путь"):
                self.make_backup()

        self.assertTrue(replaced)
        self.assertEqual(world_open_count, 2)
        self.assertFalse(self.archive.exists())
        self.assertEqual(outside_file.read_bytes(), b"outside source data")
        self.assertTrue((moved_world / "level.dat").is_file())
        self.assertFalse(any(
            path.name.startswith(f".{self.archive.name}.") and path.suffix == ".tmp"
            for path in self.archive.parent.iterdir()
        ))
        world.unlink()
        shutil.rmtree(moved_world)
        shutil.rmtree(external)

    @unittest.skipUnless(os.name == "posix", "POSIX directory-relative source I/O is required")
    def test_backup_does_not_read_directory_metadata_through_nested_symlink_swapped_after_walk(self):
        world = self.source / "world"
        external = self.root / "external-metadata-world"
        external.mkdir()
        (external / "outside.dat").write_bytes(b"outside metadata target")
        moved_world = self.root / "original-metadata-world"
        original_open = os.open
        replaced = False

        def replace_world_before_metadata_open(path, flags, *args, **kwargs):
            nonlocal replaced
            if path == "world" and kwargs.get("dir_fd") is not None and not replaced:
                replaced = True
                world.rename(moved_world)
                world.symlink_to(external, target_is_directory=True)
            return original_open(path, flags, *args, **kwargs)

        with patch("therian_backup.os.open", side_effect=replace_world_before_metadata_open):
            with self.assertRaisesRegex(
                BackupError, "Не удалось безопасно открыть исходный каталог world"
            ):
                self.make_backup()

        self.assertTrue(replaced)
        self.assertFalse(self.archive.exists())
        self.assertEqual((external / "outside.dat").read_bytes(), b"outside metadata target")
        self.assertTrue((moved_world / "level.dat").is_file())
        self.assertFalse(any(
            path.name.startswith(f".{self.archive.name}.") and path.suffix == ".tmp"
            for path in self.archive.parent.iterdir()
        ))
        world.unlink()
        shutil.rmtree(moved_world)
        shutil.rmtree(external)

    @unittest.skipUnless(os.name == "posix", "POSIX directory-relative source I/O is required")
    def test_backup_rejects_file_replaced_after_source_tree_walk(self):
        original_open = os.open
        target = self.source / "world" / "level.dat"
        displaced = self.root / "original-level.dat"
        replacement_payload = b"replacement after tree walk"
        replaced = False

        def replace_file_before_open(path, flags, *args, **kwargs):
            nonlocal replaced
            if path == "level.dat" and kwargs.get("dir_fd") is not None and not replaced:
                replaced = True
                target.rename(displaced)
                target.write_bytes(replacement_payload)
            return original_open(path, flags, *args, **kwargs)

        with patch("therian_backup.os.open", side_effect=replace_file_before_open):
            with self.assertRaisesRegex(BackupError, "Исходный файл был заменён после обхода дерева"):
                self.make_backup()

        self.assertTrue(replaced)
        self.assertFalse(self.archive.exists())
        self.assertEqual(target.read_bytes(), replacement_payload)
        self.assertTrue(displaced.is_file())
        self.assertEqual(displaced.read_bytes(), b"world-state")
        self.assertFalse(any(
            path.name.startswith(f".{self.archive.name}.") and path.suffix == ".tmp"
            for path in self.archive.parent.iterdir()
        ))
        target.unlink()
        displaced.unlink()

    def test_backup_detects_nested_directory_replacement_during_tree_walk(self):
        import therian_backup

        world = self.source / "world"
        external = self.root / "external-world"
        external.mkdir()
        (external / "outside.dat").write_bytes(b"outside")
        moved_world = self.source / "world-original"
        original_walk = therian_backup.os.walk

        def replace_world_after_root_yield(top, *args, **kwargs):
            iterator = original_walk(top, *args, **kwargs)
            first = next(iterator)
            yield first
            if Path(first[0]) == self.source:
                world.rename(moved_world)
                try:
                    world.symlink_to(external, target_is_directory=True)
                except (OSError, NotImplementedError) as exc:
                    self.skipTest(f"Directory symlink creation is unavailable: {exc}")
            yield from iterator

        with patch("therian_backup.os.walk", side_effect=replace_world_after_root_yield):
            with self.assertRaisesRegex(BackupError, "Каталог был заменён во время обхода"):
                self.make_backup()

        self.assertFalse(self.archive.exists())
        self.assertTrue(moved_world.is_dir())
        self.assertTrue(world.is_symlink())
        self.assertFalse(
            any(path.name.endswith(".tmp") for path in self.archive.parent.glob(".*.tmp"))
            if self.archive.parent.exists()
            else False
        )

    def test_backup_aborts_if_source_directory_is_replaced_before_publication(self):
        import therian_backup

        original_verify = therian_backup.verify_archive
        moved_source = self.root / "server-original"

        def verify_then_replace_source(archive_path):
            result = original_verify(archive_path)
            self.source.rename(moved_source)
            self.source.mkdir()
            return result

        with patch("therian_backup.verify_archive", side_effect=verify_then_replace_source):
            with self.assertRaisesRegex(BackupError, "Каталог исходного сервера изменился"):
                self.make_backup()

        self.assertFalse(self.archive.exists())
        self.assertTrue(moved_source.is_dir())
        self.assertTrue(self.source.is_dir())
        self.assertFalse(
            any(path.name.endswith(".tmp") for path in self.archive.parent.glob(".*.tmp"))
            if self.archive.parent.exists()
            else False
        )

    def test_backup_aborts_if_source_file_changes_during_read(self):
        target = self.source / "world" / "level.dat"
        target.write_bytes(b"before-change")
        import therian_backup
        original_hash_stream = therian_backup._hash_stream

        def mutate_after_read(stream, output=None, max_bytes=None):
            result = original_hash_stream(stream, output, max_bytes)
            target.write_bytes(b"after-change")
            return result

        with patch("therian_backup._hash_stream", side_effect=mutate_after_read):
            with self.assertRaisesRegex(BackupError, "изменился во время резервного копирования"):
                self.make_backup()
        self.assertFalse(self.archive.exists())
        self.assertFalse(any(path.name.endswith(".tmp") for path in self.archive.parent.glob(".*.tmp")) if self.archive.parent.exists() else False)

    def test_backup_uses_zip64_for_large_declared_source_files(self):
        target = self.source / "world" / "large-sparse.bin"
        target.write_bytes(b"x" * 32)
        with patch("zipfile.ZIP64_LIMIT", 16):
            self.make_backup()
        with zipfile.ZipFile(self.archive) as archive:
            info = archive.getinfo("world/large-sparse.bin")
            self.assertGreaterEqual(info.extract_version, 45)
            self.assertEqual(archive.read(info), b"x" * 32)

    def test_backup_hashes_and_archives_the_same_open_file_stream(self):
        target = self.source / "world" / "level.dat"
        target.write_bytes(b"original-payload")
        self.make_backup()
        with zipfile.ZipFile(self.archive) as archive:
            self.assertEqual(archive.read("world/level.dat"), b"original-payload")
            manifest = json.loads(archive.read(MANIFEST_NAME))
        entry = next(item for item in manifest["files"] if item["path"] == "world/level.dat")
        self.assertEqual(entry["sha256"], hashlib.sha256(b"original-payload").hexdigest())
        self.assertEqual(entry["size"], len(b"original-payload"))

    def test_backup_rejects_reparse_point_in_source_parent_path(self):
        import therian_backup

        parent = self.root / "junction-like-parent"
        parent.mkdir()
        nested_source = parent / "server"
        self.source.rename(nested_source)
        self.source = nested_source
        info = parent.lstat()
        original_check = therian_backup._is_link_or_reparse_point

        def mark_parent_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with patch("therian_backup._is_link_or_reparse_point", side_effect=mark_parent_as_reparse):
            with self.assertRaisesRegex(BackupError, "Путь исходного сервера"):
                self.make_backup()

        self.assertFalse(self.archive.exists())

    def test_backup_rejects_reparse_point_in_output_parent_path(self):
        import therian_backup

        parent = self.root / "junction-like-backup-parent"
        parent.mkdir()
        output = parent / "server.zip"
        info = parent.lstat()
        original_check = therian_backup._is_link_or_reparse_point

        def mark_parent_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with patch("therian_backup._is_link_or_reparse_point", side_effect=mark_parent_as_reparse):
            with self.assertRaisesRegex(BackupError, "Путь выходного архива"):
                create_backup(self.source, output, [], server_stopped=True)

        self.assertFalse(output.exists())

    def test_restore_rejects_reparse_point_in_destination_parent_path(self):
        import therian_backup

        self.make_backup()
        parent = self.root / "junction-like-restore-parent"
        parent.mkdir()
        target = parent / "restored"
        info = parent.lstat()
        original_check = therian_backup._is_link_or_reparse_point

        def mark_parent_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with patch("therian_backup._is_link_or_reparse_point", side_effect=mark_parent_as_reparse):
            with self.assertRaisesRegex(BackupError, "Родительский каталог восстановления"):
                restore_backup(self.archive, target)

        self.assertFalse(target.exists())

    def test_prune_rejects_reparse_point_in_parent_path(self):
        import therian_backup

        parent = self.root / "junction-like-retention-parent"
        backup_dir = parent / "archives"
        backup_dir.mkdir(parents=True)
        archive = backup_dir / "old.zip"
        create_backup(self.source, archive, [], server_stopped=True)
        info = parent.lstat()
        original_check = therian_backup._is_link_or_reparse_point

        def mark_parent_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with patch("therian_backup._is_link_or_reparse_point", side_effect=mark_parent_as_reparse):
            with self.assertRaisesRegex(BackupError, "Каталог резервных копий"):
                prune_backups(backup_dir, keep=1, apply=True)

        self.assertTrue(archive.is_file())

    def test_backup_rejects_reparse_point_directory(self):
        import therian_backup

        reparse_dir = self.source / "world" / "junction-like-directory"
        reparse_dir.mkdir()
        (reparse_dir / "outside.dat").write_bytes(b"must-not-be-walked")
        info = reparse_dir.lstat()
        original_check = therian_backup._is_link_or_reparse_point

        def mark_only_target_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with patch("therian_backup._is_link_or_reparse_point", side_effect=mark_only_target_as_reparse):
            with self.assertRaisesRegex(BackupError, "reparse points"):
                self.make_backup()

        self.assertFalse(self.archive.exists())

    def test_backup_rejects_reparse_point_file(self):
        import therian_backup

        reparse_file = self.source / "plugins" / "junction-like-file.jar"
        reparse_file.write_bytes(b"must-not-be-archived")
        info = reparse_file.lstat()
        original_check = therian_backup._is_link_or_reparse_point

        def mark_only_target_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with patch("therian_backup._is_link_or_reparse_point", side_effect=mark_only_target_as_reparse):
            with self.assertRaisesRegex(BackupError, "reparse points"):
                self.make_backup()

        self.assertFalse(self.archive.exists())

    def test_cleanup_staging_does_not_recurse_into_reparse_directory(self):
        import therian_backup

        staging = self.root / "junction-like-staging"
        staging.mkdir()
        sentinel = staging / "outside.dat"
        sentinel.write_bytes(b"must-remain")
        info = staging.lstat()
        original_check = therian_backup._is_link_or_reparse_point

        def mark_staging_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with patch("therian_backup._is_link_or_reparse_point", side_effect=mark_staging_as_reparse):
            self.assertFalse(_cleanup_staging(staging))

        self.assertTrue(staging.is_dir())
        self.assertEqual(sentinel.read_bytes(), b"must-remain")

    def test_prune_rejects_reparse_backup_directory(self):
        import therian_backup

        backup_dir = self.root / "reparse-retention"
        backup_dir.mkdir()
        archive = backup_dir / "old.zip"
        create_backup(self.source, archive, [], server_stopped=True)
        info = backup_dir.lstat()
        original_check = therian_backup._is_link_or_reparse_point

        def mark_backup_dir_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with patch("therian_backup._is_link_or_reparse_point", side_effect=mark_backup_dir_as_reparse):
            with self.assertRaisesRegex(BackupError, "reparse point"):
                prune_backups(backup_dir, keep=1, apply=True)

        self.assertTrue(archive.is_file())

    def test_backup_rejects_symlink_file_and_directory(self):
        file_link = self.source / "plugins" / "linked-config.yml"
        try:
            file_link.symlink_to(self.source / "plugins" / "config.yml")
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is not permitted in this environment")
        with self.assertRaisesRegex(BackupError, "Символическая ссылка запрещена|Поддерживаются только обычные файлы"):
            create_backup(self.source, self.archive, [], server_stopped=True)

        file_link.unlink()
        directory_link = self.source / "linked-world"
        directory_link.symlink_to(self.source / "world", target_is_directory=True)
        with self.assertRaisesRegex(BackupError, "Символическая ссылка запрещена"):
            create_backup(self.source, self.archive, [], server_stopped=True)

    @unittest.skipUnless(os.name == "posix", "FIFO is a POSIX filesystem object")
    def test_backup_rejects_fifo_special_file(self):
        import stat as stat_module
        special = self.source / "plugins" / "special-pipe"
        os.mkfifo(special)
        with self.assertRaisesRegex(BackupError, "Поддерживаются только обычные файлы"):
            create_backup(self.source, self.archive, [], server_stopped=True)

    def test_nested_plugin_cache_is_preserved(self):
        nested_cache = self.source / "plugins" / "cache"
        nested_cache.mkdir()
        durable_data = nested_cache / "index.dat"
        durable_data.write_bytes(b"persistent-plugin-state")

        self.make_backup()

        with zipfile.ZipFile(self.archive) as archive:
            self.assertIn("plugins/cache/index.dat", archive.namelist())
        target = self.root / "nested-cache-restored"
        restore_backup(self.archive, target)
        self.assertEqual(
            (target / "plugins" / "cache" / "index.dat").read_bytes(),
            b"persistent-plugin-state",
        )

    def test_restore_applies_timestamp_before_restrictive_permissions(self):
        import therian_backup

        target = self.root / "metadata-order-target"
        metadata = {"mode": 0o400, "mtime_ns": 1_700_000_000_123_456_700}
        calls = []

        def record_utime(path, *, ns):
            calls.append(("utime", path, ns))

        def record_chmod(path, mode):
            calls.append(("chmod", path, mode))

        with patch.object(therian_backup.os, "utime", side_effect=record_utime):
            with patch.object(therian_backup.os, "chmod", side_effect=record_chmod):
                therian_backup._apply_metadata(target, metadata)

        self.assertEqual(calls[0], ("utime", target, (metadata["mtime_ns"], metadata["mtime_ns"])))
        if os.name == "posix":
            self.assertEqual(calls[1], ("chmod", target, metadata["mode"]))
            self.assertEqual(len(calls), 2)
        else:
            self.assertEqual(len(calls), 1)

    @unittest.skipUnless(os.name == "posix", "POSIX permission behavior is not available")
    def test_restore_does_not_apply_permissions_if_timestamp_update_fails(self):
        import therian_backup

        target = self.root / "metadata-failure-target"
        metadata = {"mode": 0o400, "mtime_ns": 1_700_000_000_123_456_700}
        with patch.object(
            therian_backup.os,
            "utime",
            side_effect=PermissionError("simulated timestamp update failure"),
        ):
            with patch.object(therian_backup.os, "chmod") as chmod:
                with self.assertRaisesRegex(PermissionError, "timestamp update failure"):
                    therian_backup._apply_metadata(target, metadata)
        chmod.assert_not_called()

    def test_metadata_accepts_signed_64_bit_timestamps(self):
        _validate_metadata({"mode": 0o644, "mtime_ns": -1}, "world/old-file.dat")
        _validate_metadata({"mode": 0o644, "mtime_ns": -(2**63)}, "world/old-file.dat")
        _validate_metadata({"mode": 0o644, "mtime_ns": 2**63 - 1}, "world/old-file.dat")
        for value in (-(2**63) - 1, 2**63, True, 1.5, "1"):
            with self.subTest(mtime_ns=value), self.assertRaises(BackupError):
                _validate_metadata({"mode": 0o644, "mtime_ns": value}, "world/old-file.dat")

    @unittest.skipUnless(os.name == "posix", "Pre-epoch timestamp behavior is tested on POSIX")
    def test_backup_and_restore_preserve_pre_epoch_file_timestamp(self):
        target = self.source / "world" / "pre-epoch.dat"
        target.write_bytes(b"historical data")
        timestamp_ns = -1_000_000_000
        try:
            os.utime(target, ns=(timestamp_ns, timestamp_ns))
        except (OSError, OverflowError) as exc:
            self.skipTest(f"Filesystem does not support pre-epoch timestamps: {exc}")
        self.make_backup()
        restored = self.root / "pre-epoch-restored"
        restore_backup(self.archive, restored)
        self.assertEqual((restored / "world" / "pre-epoch.dat").stat().st_mtime_ns, timestamp_ns)

    def test_metadata_rejects_setuid_and_setgid_bits(self):
        for mode in (0o4755, 0o2755, 0o1755, 0o7777):
            with self.subTest(mode=oct(mode)), self.assertRaises(BackupError):
                _validate_metadata({"mode": mode, "mtime_ns": 1}, "plugins/example.bin")

    @unittest.skipUnless(os.name == "posix", "POSIX permission bits are not available")
    def test_backup_strips_special_permission_bits(self):
        target = self.source / "plugins" / "special-mode.bin"
        target.write_bytes(b"plugin data")
        try:
            os.chmod(target, 0o4755)
        except OSError as exc:
            self.skipTest(f"Cannot set test setuid bit: {exc}")
        if stat.S_IMODE(target.stat().st_mode) & 0o7000 == 0:
            self.skipTest("Filesystem does not preserve special permission bits")

        self.make_backup()
        with zipfile.ZipFile(self.archive) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
        item = next(entry for entry in manifest["files"] if entry["path"] == "plugins/special-mode.bin")
        self.assertEqual(item["mode"], 0o755)
        restored = self.root / "special-mode-restored"
        restore_backup(self.archive, restored)
        restored_mode = stat.S_IMODE((restored / "plugins" / "special-mode.bin").stat().st_mode)
        self.assertEqual(restored_mode & 0o7000, 0)

    def test_creates_manifest_and_excludes_transient_logs(self):
        manifest = self.make_backup()
        self.assertEqual(manifest["file_count"], 2)
        self.assertEqual(manifest["directory_count"], 3)
        self.assertTrue(self.archive.exists())
        with zipfile.ZipFile(self.archive) as zf:
            self.assertIn(MANIFEST_NAME, zf.namelist())
            self.assertNotIn("logs/latest.log", zf.namelist())

    def test_streams_large_file_through_backup_verify_and_restore(self):
        large = self.source / "world" / "region-large.bin"
        payload = (b"THERIAN-WORLD-DATA-" * 600_000)  # about 11 MiB
        large.write_bytes(payload)
        self.make_backup()
        self.assertEqual(verify_archive(self.archive)["file_count"], 3)
        target = self.root / "large-restored"
        restore_backup(self.archive, target)
        self.assertEqual((target / "world" / "region-large.bin").stat().st_size, len(payload))
        self.assertEqual((target / "world" / "region-large.bin").read_bytes(), payload)

    def test_open_zip_archive_preserves_interrupt_when_stream_close_fails(self):
        self.make_backup()
        opened_streams = []
        opened_descriptors = []
        original_fdopen = os.fdopen

        class CloseRaisesAfterClosing:
            def __init__(self, stream):
                self.stream = stream

            @property
            def closed(self):
                return self.stream.closed

            def close(self):
                self.stream.close()
                raise OSError("simulated stream close failure")

            def __getattr__(self, name):
                return getattr(self.stream, name)

        def fdopen_then_wrap(fd, *args, **kwargs):
            opened_descriptors.append(fd)
            wrapped = CloseRaisesAfterClosing(original_fdopen(fd, *args, **kwargs))
            opened_streams.append(wrapped)
            return wrapped

        with patch("therian_backup.os.fdopen", side_effect=fdopen_then_wrap):
            with patch(
                "therian_backup.zipfile.ZipFile",
                side_effect=KeyboardInterrupt("simulated interruption during ZIP open"),
            ):
                with self.assertRaisesRegex(
                    KeyboardInterrupt, "simulated interruption during ZIP open"
                ):
                    verify_archive(self.archive)

        self.assertEqual(len(opened_streams), 1)
        self.assertTrue(opened_streams[0].closed)
        self.assertEqual(len(opened_descriptors), 1)
        with self.assertRaises(OSError):
            os.fstat(opened_descriptors[0])

    @unittest.skipUnless(os.name == "posix", "FIFO filesystem objects require POSIX")
    def test_open_zip_archive_rejects_fifo_before_open(self):
        archive_pipe = self.root / "archive-pipe.zip"
        os.mkfifo(archive_pipe)
        with patch(
            "therian_backup.os.open",
            side_effect=AssertionError("FIFO must be rejected before open"),
        ):
            with self.assertRaisesRegex(BackupError, "обычный файл"):
                verify_archive(archive_pipe)

    def test_open_zip_archive_rejects_unavailable_file_index_before_open(self):
        self.make_backup()
        original_lstat = Path.lstat

        def hide_archive_file_index(path_obj, *args, **kwargs):
            info = original_lstat(path_obj, *args, **kwargs)
            if path_obj == self.archive:
                return SimpleNamespace(
                    st_mode=info.st_mode, st_dev=info.st_dev, st_ino=0
                )
            return info

        with patch(
            "therian_backup.Path.lstat", new=hide_archive_file_index
        ):
            with patch(
                "therian_backup.os.open",
                side_effect=AssertionError("archive must be rejected before open"),
            ):
                with self.assertRaisesRegex(
                    BackupError, "не предоставляет устойчивый идентификатор"
                ):
                    verify_archive(self.archive)

    def test_open_zip_archive_converts_struct_error_from_zipfile_constructor(self):
        self.make_backup()
        with patch(
            "therian_backup.zipfile.ZipFile",
            side_effect=struct.error("simulated malformed central directory"),
        ):
            with self.assertRaisesRegex(BackupError, "Некорректный ZIP-архив"):
                verify_archive(self.archive)

    def test_verify_archive_converts_struct_error_from_directory_listing(self):
        self.make_backup()

        class BrokenZipArchive:
            def __init__(self, *args, **kwargs):
                pass

            def infolist(self):
                raise struct.error("simulated malformed central directory record")

            def close(self):
                pass

        with patch(
            "therian_backup.zipfile.ZipFile", side_effect=BrokenZipArchive
        ):
            with self.assertRaisesRegex(
                BackupError, "Не удалось проверить содержимое ZIP-архива"
            ):
                verify_archive(self.archive)

    def test_open_zip_archive_closes_owned_stream(self):
        self.make_backup()
        with _open_zip_archive(self.archive) as archive:
            stream = archive.fp
            self.assertIsNotNone(stream)
            self.assertFalse(stream.closed)
        self.assertTrue(stream.closed)

    def test_verify_detects_valid_archive(self):
        self.make_backup()
        self.assertEqual(verify_archive(self.archive)["file_count"], 2)

    def test_refuses_overwrite_backup(self):
        self.make_backup()
        with self.assertRaises(BackupError):
            self.make_backup()

    def test_restores_legacy_schema_v1_archive(self):
        payload = b"legacy-world-state"
        manifest = {
            "schema_version": 1,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "file_count": 1,
            "files": [{
                "path": "world/region/level.dat",
                "size": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }],
        }
        archive = self.root / "legacy-v1.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("world/region/level.dat", payload)
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))

        verified = verify_archive(archive)
        self.assertEqual(verified["schema_version"], 1)
        target = self.root / "legacy-restored"
        restore_backup(archive, target)
        self.assertEqual((target / "world" / "region" / "level.dat").read_bytes(), payload)

    def test_verify_reports_non_zip_input_as_backup_error(self):
        invalid = self.root / "not-a-zip.zip"
        invalid.write_bytes(b"not a ZIP archive")
        with self.assertRaisesRegex(BackupError, "Некорректный ZIP-архив"):
            verify_archive(invalid)

    def test_rejects_non_regular_manifest_zip_entries(self):
        manifest = {
            "schema_version": 2,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 0,
            "directory_count": 0,
            "directories": [],
            "files": [],
        }
        for file_type in (stat.S_IFIFO, stat.S_IFCHR, stat.S_IFBLK, stat.S_IFSOCK, stat.S_IFLNK):
            with self.subTest(file_type=oct(file_type)):
                archive = self.root / f"manifest-type-{file_type:o}.zip"
                info = zipfile.ZipInfo(MANIFEST_NAME)
                info.create_system = 3
                info.external_attr = (file_type | 0o600) << 16
                with zipfile.ZipFile(archive, "w") as zf:
                    zf.writestr(info, json.dumps(manifest))
                with self.assertRaisesRegex(BackupError, "Manifest должен быть обычным файлом"):
                    verify_archive(archive)

    def test_rejects_deeply_nested_manifest_as_backup_error(self):
        nested = "[" * 1500 + "0" + "]" * 1500
        manifest_text = '{"schema_version":2,"unexpected":' + nested + "}"
        archive = self.root / "deep-manifest.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr(MANIFEST_NAME, manifest_text)
        with self.assertRaisesRegex(BackupError, "Manifest повреждён"):
            verify_archive(archive)

    def test_rejects_manifest_above_configured_size_limit(self):
        archive = self.root / "oversized-manifest.zip"
        manifest = {
            "schema_version": 2,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 1,
            "directory_count": 0,
            "directories": [],
            "files": [{"path": "level.dat", "size": 1, "sha256": hashlib.sha256(b"x").hexdigest(), "mode": 0o644, "mtime_ns": 1}],
        }
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("level.dat", b"x")
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))
        with patch("therian_backup.MAX_MANIFEST_BYTES", 1):
            with self.assertRaisesRegex(BackupError, "превышает допустимый размер"):
                verify_archive(archive)

    def test_rejects_duplicate_manifest_keys(self):
        archive = self.root / "duplicate-manifest-key.zip"
        manifest = (
            '{"schema_version":2,"schema_version":2,'
            '"created_utc":"2026-12-22T00:00:00+00:00",'
            '"source_directory_name":"server",'
            '"root_metadata":{"mode":493,"mtime_ns":1},'
            '"file_count":1,"directory_count":0,"directories":[],'
            '"files":[{"path":"level.dat","size":1,"sha256":"'
            + hashlib.sha256(b"x").hexdigest()
            + '","mode":420,"mtime_ns":1}]}'
        )
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("level.dat", b"x")
            zf.writestr(MANIFEST_NAME, manifest)
        with self.assertRaisesRegex(BackupError, "повторяющийся ключ"):
            verify_archive(archive)

    def test_rejects_boolean_manifest_schema_version(self):
        manifest = {
            "schema_version": True,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "file_count": 1,
            "files": [{"path": "level.dat", "size": 1, "sha256": hashlib.sha256(b"x").hexdigest()}],
        }
        archive = self.root / "boolean-schema.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("level.dat", b"x")
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))
        with self.assertRaisesRegex(BackupError, "версия manifest"):
            verify_archive(archive)

    def test_restore_cleans_staging_after_destination_write_failure(self):
        import therian_backup

        self.make_backup()
        target = self.root / "restore-write-failure"
        original_hash_stream = therian_backup._hash_stream

        def fail_when_writing_destination(stream, output=None, max_bytes=None):
            if output is not None:
                raise OSError("simulated restore disk write failure")
            return original_hash_stream(stream, output, max_bytes)

        with patch(
            "therian_backup._hash_stream",
            side_effect=fail_when_writing_destination,
        ):
            with self.assertRaisesRegex(OSError, "simulated restore disk write failure"):
                restore_backup(self.archive, target)

        self.assertFalse(target.exists())
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    @unittest.skipUnless(os.name == "posix", "POSIX mode behavior is not available")
    def test_restore_cleans_staging_after_nested_directory_becomes_unreadable(self):
        import therian_backup

        self.make_backup()
        target = self.root / "restore-restrictive-directory"
        original_apply_metadata = therian_backup._apply_metadata
        original_open = os.open
        denied_child_open = False
        restrictive_mode_applied = False

        def apply_restrictive_metadata_then_fail(path, metadata, **kwargs):
            nonlocal restrictive_mode_applied
            original_apply_metadata(path, metadata, **kwargs)
            if path.name == "world" and path.is_dir():
                os.chmod(path, 0)
                restrictive_mode_applied = True
                raise BackupError("simulated failure after restrictive directory mode")

        def deny_first_child_open(path, flags, *args, **kwargs):
            nonlocal denied_child_open
            if path == "world" and restrictive_mode_applied and not denied_child_open:
                denied_child_open = True
                raise PermissionError("simulated mode-000 directory open failure")
            return original_open(path, flags, *args, **kwargs)

        with patch(
            "therian_backup._apply_metadata",
            side_effect=apply_restrictive_metadata_then_fail,
        ):
            with patch("therian_backup.os.open", side_effect=deny_first_child_open):
                with self.assertRaisesRegex(
                    BackupError, "simulated failure after restrictive directory mode"
                ):
                    restore_backup(self.archive, target)

        self.assertTrue(denied_child_open)
        self.assertFalse(target.exists())
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    @unittest.skipUnless(os.name == "posix", "POSIX directory permission behavior is required")
    def test_restore_cleans_staging_after_root_directory_becomes_unreadable(self):
        import therian_backup

        self.make_backup()
        target = self.root / "restore-restrictive-root"
        original_apply_metadata = therian_backup._apply_metadata
        restrictive_mode_applied = False

        def apply_root_mode_then_fail(path, metadata, **kwargs):
            nonlocal restrictive_mode_applied
            original_apply_metadata(path, metadata, **kwargs)
            if path.parent == self.root and path.name.startswith(f".{target.name}.restore-"):
                os.chmod(path, 0)
                restrictive_mode_applied = True
                raise BackupError("simulated failure after staging root mode 000")

        with patch(
            "therian_backup._apply_metadata",
            side_effect=apply_root_mode_then_fail,
        ):
            with self.assertRaisesRegex(
                BackupError, "simulated failure after staging root mode 000"
            ):
                restore_backup(self.archive, target)

        self.assertTrue(restrictive_mode_applied)
        self.assertFalse(target.exists())
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    def test_restore_cleans_staging_when_interrupted(self):
        import therian_backup

        self.make_backup()
        target = self.root / "restore-interrupted"
        original_hash_stream = therian_backup._hash_stream

        def interrupt_when_writing_destination(stream, output=None, max_bytes=None):
            if output is not None:
                raise KeyboardInterrupt()
            return original_hash_stream(stream, output, max_bytes)

        with patch(
            "therian_backup._hash_stream",
            side_effect=interrupt_when_writing_destination,
        ):
            with self.assertRaises(KeyboardInterrupt):
                restore_backup(self.archive, target)

        self.assertFalse(target.exists())
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    def test_restore_reports_published_destination_if_interrupted_after_rename(self):
        import therian_backup

        self.make_backup()
        target = self.root / "restore-interrupted-after-publication"
        original_publish = therian_backup._publish_directory_noreplace

        def publish_then_interrupt(staging, destination, *, parent_fd=None):
            original_publish(staging, destination, parent_fd=parent_fd)
            raise KeyboardInterrupt("simulated publication interrupt")

        with patch(
            "therian_backup._publish_directory_noreplace",
            side_effect=publish_then_interrupt,
        ):
            with self.assertRaisesRegex(BackupError, "Восстановление уже опубликовано") as raised:
                restore_backup(self.archive, target)

        self.assertIn("simulated publication interrupt", str(raised.exception))
        self.assertEqual(
            (target / "world" / "level.dat").read_bytes(),
            b"world-state",
        )
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    @unittest.skipUnless(os.name == "posix", "POSIX symlink replacement behavior is required")
    @unittest.skipUnless(os.name == "posix", "POSIX descriptor capability is required")
    @unittest.skipUnless(os.name == "posix", "POSIX staging directory descriptors are required")
    def test_open_staging_directory_fd_closes_root_and_intermediate_descriptors(self):
        import therian_backup

        staging = self.root / "staging-descriptor-ownership"
        (staging / "a" / "b").mkdir(parents=True)
        expected = staging.stat()
        original_open = os.open
        original_fstat = os.fstat
        original_close = os.close
        descriptors = {}

        def capture_open(path, flags, *args, **kwargs):
            descriptor = original_open(path, flags, *args, **kwargs)
            parent_fd = kwargs.get("dir_fd")
            if Path(path) == staging and parent_fd is None:
                descriptors["root"] = descriptor
            elif path == "a" and parent_fd == descriptors.get("root"):
                descriptors["a"] = descriptor
            elif path == "b" and parent_fd == descriptors.get("a"):
                descriptors["final"] = descriptor
            return descriptor

        with patch("therian_backup.os.open", side_effect=capture_open):
            final_fd = therian_backup._open_staging_directory_fd(
                staging, (expected.st_dev, expected.st_ino), "a/b"
            )

        self.assertEqual(set(descriptors), {"root", "a", "final"})
        self.assertEqual(final_fd, descriptors["final"])
        for key in ("root", "a"):
            with self.subTest(descriptor=key), self.assertRaises(OSError):
                original_fstat(descriptors[key])
        self.assertTrue(stat.S_ISDIR(original_fstat(final_fd).st_mode))
        original_close(final_fd)

    def test_restore_fails_closed_without_descriptor_relative_staging_io(self):
        self.make_backup()
        target = self.root / "missing-parent" / "descriptor-io-unavailable"

        with patch(
            "therian_backup._supports_staging_directory_descriptors",
            return_value=False,
        ):
            with self.assertRaisesRegex(BackupError, "безопасное восстановление через"):
                restore_backup(self.archive, target)

        self.assertFalse(target.exists())
        self.assertFalse(target.is_symlink())
        self.assertFalse(target.parent.exists())
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    def test_restore_fails_closed_on_windows_without_handle_relative_staging_io(self):
        self.make_backup()
        target = self.root / "windows-restore-disabled" / "restored"

        # sys.platform selects the production Windows branch without changing
        # os.name, which pathlib uses to construct native Path implementations.
        with patch("therian_backup.sys.platform", "win32"):
            with self.assertRaisesRegex(
                BackupError, "handle-relative I/O ещё не реализована"
            ):
                restore_backup(self.archive, target)

        self.assertFalse(target.parent.exists())
        self.assertFalse(target.exists())
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    def test_restore_stops_if_staging_root_is_replaced_before_extraction(self):
        import therian_backup

        self.make_backup()
        target = self.root / "staging-root-replacement"
        outside = self.root / "outside-staging-target"
        outside.mkdir()
        displaced = self.root / "displaced-original-staging"
        original_verify = therian_backup._verify_staging_identity
        replaced = False

        def replace_staging_then_verify(path, expected_identity):
            nonlocal replaced
            if not replaced:
                replaced = True
                path.rename(displaced)
                path.symlink_to(outside, target_is_directory=True)
            return original_verify(path, expected_identity)

        with patch(
            "therian_backup._verify_staging_identity",
            side_effect=replace_staging_then_verify,
        ):
            with self.assertRaisesRegex(BackupError, "временный каталог не удалось удалить"):
                restore_backup(self.archive, target)

        self.assertTrue(replaced)
        self.assertTrue(target.parent.is_dir())
        self.assertEqual(list(outside.iterdir()), [])
        self.assertTrue(displaced.is_dir())
        staging_links = [p for p in self.root.glob(f".{target.name}.restore-*") if p.is_symlink()]
        self.assertEqual(len(staging_links), 1)
        staging_links[0].unlink()
        shutil.rmtree(displaced)

    @unittest.skipUnless(
        os.name == "posix",
        "POSIX directory-relative symlink replacement behavior is required",
    )
    def test_restore_does_not_write_through_nested_symlink_swapped_after_path_check(self):
        import therian_backup

        self.make_backup()
        target = self.root / "nested-staging-swap-after-check"
        outside = self.root / "outside-after-check"
        outside.mkdir()
        displaced = self.root / "displaced-world-after-check"
        original_verify = therian_backup._verify_staging_path
        replaced = False

        def swap_nested_after_successful_path_check(staging, expected_identity, relative, *, leaf_type=None):
            nonlocal replaced
            result = original_verify(
                staging, expected_identity, relative, leaf_type=leaf_type
            )
            if relative == "world/level.dat" and not replaced:
                replaced = True
                nested = staging / "world"
                nested.rename(displaced)
                nested.symlink_to(outside, target_is_directory=True)
            return result

        with patch(
            "therian_backup._verify_staging_path",
            side_effect=swap_nested_after_successful_path_check,
        ):
            with self.assertRaisesRegex(BackupError, "Компонент пути staging был заменён"):
                restore_backup(self.archive, target)

        self.assertTrue(replaced)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertTrue(displaced.is_dir())
        self.assertFalse(target.exists())
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))
        shutil.rmtree(displaced)

    def test_restore_refuses_replaced_nested_staging_directory(self):
        import therian_backup

        self.make_backup()
        target = self.root / "nested-staging-replacement"
        outside = self.root / "outside-nested-staging"
        outside.mkdir()
        displaced = self.root / "displaced-world-directory"
        original_verify = therian_backup._verify_staging_path
        replaced = False

        def replace_nested_directory_then_verify(staging, expected_identity, relative, *, leaf_type=None):
            nonlocal replaced
            if relative == "world/level.dat" and not replaced:
                replaced = True
                nested = staging / "world"
                nested.rename(displaced)
                nested.symlink_to(outside, target_is_directory=True)
            return original_verify(
                staging, expected_identity, relative, leaf_type=leaf_type
            )

        with patch(
            "therian_backup._verify_staging_path",
            side_effect=replace_nested_directory_then_verify,
        ):
            with self.assertRaisesRegex(BackupError, "ссылкой или reparse point"):
                restore_backup(self.archive, target)

        self.assertTrue(replaced)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertTrue(displaced.is_dir())
        self.assertFalse(target.exists())
        self.assertFalse(any(self.root.glob(f".{target.name}.restore-*")))
        shutil.rmtree(displaced)

    @unittest.skipUnless(os.name == "posix", "POSIX symlink replacement behavior is required")
    def test_restore_rechecks_staging_after_root_metadata_before_publish(self):
        import therian_backup

        self.make_backup()
        target = self.root / "staging-publish-replacement"
        outside = self.root / "outside-publish-target"
        outside.mkdir()
        displaced = self.root / "displaced-prepublish-staging"
        original_apply = therian_backup._apply_metadata
        replaced = False

        def apply_metadata_then_replace_root(path, metadata, **kwargs):
            nonlocal replaced
            original_apply(path, metadata, **kwargs)
            if (
                not replaced
                and path.parent == self.root
                and path.name.startswith(f".{target.name}.restore-")
            ):
                replaced = True
                path.rename(displaced)
                path.symlink_to(outside, target_is_directory=True)

        with patch(
            "therian_backup._apply_metadata",
            side_effect=apply_metadata_then_replace_root,
        ):
            with self.assertRaisesRegex(BackupError, "временный каталог не удалось удалить"):
                restore_backup(self.archive, target)

        self.assertTrue(replaced)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertTrue(displaced.is_dir())
        self.assertFalse(target.exists())
        staging_links = [p for p in self.root.glob(f".{target.name}.restore-*") if p.is_symlink()]
        self.assertEqual(len(staging_links), 1)
        staging_links[0].unlink()
        shutil.rmtree(displaced)

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative restore is required")
    def test_restore_closes_parent_fd_when_file_fd_close_fails(self):
        self.make_backup()
        target = self.root / "restore-close-error"
        original_open = os.open
        original_close = os.close
        original_fstat = os.fstat
        descriptors = {}
        close_events = []
        file_close_attempted = False
        parent_close_attempted = False

        def capture_open(path, flags, *args, **kwargs):
            descriptor = original_open(path, flags, *args, **kwargs)
            if (
                "file" not in descriptors
                and kwargs.get("dir_fd") is not None
                and flags & os.O_CREAT
                and flags & os.O_EXCL
            ):
                descriptors["file"] = descriptor
                descriptors["parent"] = kwargs["dir_fd"]
            return descriptor

        def close_with_ambiguous_file_error(descriptor):
            nonlocal file_close_attempted, parent_close_attempted
            if descriptors and descriptor == descriptors["file"] and not file_close_attempted:
                file_close_attempted = True
                close_events.append("file")
                original_close(descriptor)
                raise OSError("simulated ambiguous restore file close failure")
            if descriptors and descriptor == descriptors["parent"] and not parent_close_attempted:
                parent_close_attempted = True
                close_events.append("parent")
                return original_close(descriptor)
            return original_close(descriptor)

        with patch("therian_backup.os.open", side_effect=capture_open):
            with patch("therian_backup.os.close", side_effect=close_with_ambiguous_file_error):
                with self.assertRaisesRegex(
                    BackupError, "Не удалось закрыть дескрипторы staging для файла"
                ):
                    restore_backup(self.archive, target)

        self.assertIn("file", descriptors)
        self.assertIn("parent", descriptors)
        self.assertEqual(close_events, ["file", "parent"])
        self.assertTrue(file_close_attempted)
        self.assertTrue(parent_close_attempted)
        for descriptor in (descriptors["file"], descriptors["parent"]):
            with self.subTest(descriptor=descriptor), self.assertRaises(OSError):
                original_fstat(descriptor)
        self.assertFalse(target.exists())
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    @unittest.skipUnless(os.name == "posix", "POSIX restore durability is required")
    def test_restore_does_not_publish_when_file_fsync_fails(self):
        self.make_backup()
        target = self.root / "restore-file-fsync-failure"

        with patch(
            "therian_backup.os.fsync",
            side_effect=OSError("simulated restored file fsync failure"),
        ):
            with self.assertRaisesRegex(OSError, "simulated restored file fsync failure"):
                restore_backup(self.archive, target)

        self.assertFalse(target.exists())
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    @unittest.skipUnless(os.name == "posix", "POSIX directory fsync is required")
    def test_restore_does_not_publish_when_staging_directory_fsync_fails(self):
        self.make_backup()
        target = self.root / "restore-directory-fsync-failure"
        original_fsync = os.fsync

        def fail_directory_fsync(descriptor):
            if stat.S_ISDIR(os.fstat(descriptor).st_mode):
                raise OSError("simulated restored staging directory fsync failure")
            return original_fsync(descriptor)

        with patch("therian_backup.os.fsync", side_effect=fail_directory_fsync):
            with self.assertRaisesRegex(
                OSError, "simulated restored staging directory fsync failure"
            ):
                restore_backup(self.archive, target)

        self.assertFalse(target.exists())
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    @unittest.skipUnless(os.name == "posix", "POSIX parent directory fsync is required")
    def test_restore_reports_published_destination_when_parent_fsync_fails(self):
        self.make_backup()
        target = self.root / "restore-parent-fsync-failure"
        parent_info = self.root.lstat()
        parent_identity = (parent_info.st_dev, parent_info.st_ino)
        original_fsync = os.fsync

        def fail_destination_parent_fsync(descriptor):
            info = os.fstat(descriptor)
            if (
                stat.S_ISDIR(info.st_mode)
                and (info.st_dev, info.st_ino) == parent_identity
            ):
                raise OSError("simulated destination parent directory fsync failure")
            return original_fsync(descriptor)

        with patch("therian_backup.os.fsync", side_effect=fail_destination_parent_fsync):
            with self.assertRaisesRegex(
                BackupError, "сохранение записи каталога назначения не подтверждено"
            ) as raised:
                restore_backup(self.archive, target)

        self.assertIn("simulated destination parent directory fsync failure", str(raised.exception))
        self.assertTrue(target.is_dir())
        self.assertEqual((target / "world" / "level.dat").read_bytes(), b"world-state")
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    def test_restore_recreates_files(self):
        self.make_backup()
        target = self.root / "restored"
        restore_backup(self.archive, target)
        self.assertEqual((target / "world" / "level.dat").read_bytes(), b"world-state")
        restored_file = target / "plugins" / "config.yml"
        self.assertEqual(restored_file.read_text(encoding="utf-8"), "enabled: true\n")
        self.assertTrue((target / "plugins" / "empty-data").is_dir())
        self.assertEqual((target / "plugins" / "empty-data").stat().st_mtime_ns, self.expected_empty_mtime)
        self.assertEqual(restored_file.stat().st_mtime_ns, self.expected_file_mtime)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(restored_file.stat().st_mode), 0o640)
        self.assertFalse((target / "logs").exists())
        self.assertEqual(target.stat().st_mtime_ns, self.expected_root_mtime)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o750)

    @unittest.skipUnless(os.name == "posix", "Replacing an open archive is platform-dependent")
    def test_restore_uses_the_same_archive_after_validation(self):
        self.make_backup()
        replacement_source = self.root / "replacement-server"
        shutil.copytree(self.source, replacement_source)
        (replacement_source / "world" / "level.dat").write_bytes(b"replacement-world-state")
        replacement_archive = self.root / "replacement.zip"
        create_backup(replacement_source, replacement_archive, [], server_stopped=True)

        import therian_backup
        original_verify = therian_backup._verify_open_archive

        def verify_then_replace_open_path(archive):
            manifest = original_verify(archive)
            os.replace(replacement_archive, self.archive)
            return manifest

        target = self.root / "same-open-file-restored"
        with patch("therian_backup._verify_open_archive", side_effect=verify_then_replace_open_path):
            restore_backup(self.archive, target)

        self.assertEqual(
            (target / "world" / "level.dat").read_bytes(),
            b"world-state",
        )

    def test_restore_checks_free_space_before_creating_staging(self):
        self.make_backup()
        target = self.root / "insufficient-space"
        usage = type("Usage", (), {"free": 0})()
        with patch("therian_backup.shutil.disk_usage", return_value=usage):
            with self.assertRaisesRegex(BackupError, "Недостаточно свободного места"):
                restore_backup(self.archive, target)
        self.assertFalse(target.exists())
        self.assertFalse(any(path.name.startswith(".insufficient-space.restore-") for path in self.root.iterdir()))

    @unittest.skipUnless(os.name == "posix", "POSIX permission behavior is not available")
    def test_restore_cleans_staging_when_timestamp_application_fails(self):
        import therian_backup

        self.make_backup()
        target = self.root / "timestamp-failure-restore"
        with patch.object(
            therian_backup.os,
            "utime",
            side_effect=PermissionError("simulated timestamp application failure"),
        ):
            with self.assertRaisesRegex(PermissionError, "timestamp application failure"):
                restore_backup(self.archive, target)

        self.assertFalse(target.exists())
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative restore is required")
    def test_restore_preserves_fdopen_error_when_duplicate_close_fails(self):
        self.make_backup()
        target = self.root / "fdopen-close-error-restore"
        original_fdopen = os.fdopen
        original_close = os.close
        duplicated_descriptors = []

        def fail_target_fdopen(descriptor, mode, *args, **kwargs):
            if mode == "wb":
                duplicated_descriptors.append(descriptor)
                raise OSError("simulated target fdopen failure")
            return original_fdopen(descriptor, mode, *args, **kwargs)

        def fail_duplicate_close(descriptor):
            if descriptor in duplicated_descriptors:
                raise OSError("simulated duplicate close failure")
            return original_close(descriptor)

        try:
            with patch("therian_backup.os.fdopen", side_effect=fail_target_fdopen):
                with patch("therian_backup.os.close", side_effect=fail_duplicate_close):
                    with self.assertRaisesRegex(
                        BackupError,
                        "simulated duplicate close failure.*simulated target fdopen failure",
                    ):
                        restore_backup(self.archive, target)
        finally:
            for descriptor in duplicated_descriptors:
                try:
                    original_close(descriptor)
                except OSError:
                    pass

        self.assertFalse(target.exists())
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    def test_restore_removes_staging_when_metadata_application_fails(self):
        self.make_backup()
        target = self.root / "metadata-failure-restore"
        with patch(
            "therian_backup._apply_metadata",
            side_effect=BackupError("simulated metadata failure"),
        ):
            with patch("therian_backup.os.chmod", side_effect=PermissionError("cleanup chmod failed")):
                with self.assertRaisesRegex(BackupError, "simulated metadata failure"):
                    restore_backup(self.archive, target)

        self.assertFalse(target.exists())
        self.assertFalse(
            any(path.name.startswith(f".{target.name}.restore-") for path in self.root.iterdir())
        )

    def test_restore_reports_staging_directory_when_cleanup_fails(self):
        self.make_backup()
        target = self.root / "cleanup-failure-restore"
        with patch(
            "therian_backup._apply_metadata",
            side_effect=BackupError("simulated metadata failure"),
        ):
            with patch(
                "therian_backup.shutil.rmtree",
                side_effect=PermissionError("simulated staging cleanup failure"),
            ):
                with self.assertRaisesRegex(
                    BackupError, "временный каталог не удалось удалить"
                ) as raised:
                    restore_backup(self.archive, target)

        self.assertIn("simulated metadata failure", str(raised.exception))
        leftovers = list(self.root.glob(f".{target.name}.restore-*"))
        self.assertEqual(len(leftovers), 1)
        shutil.rmtree(leftovers[0])

    def test_restore_does_not_create_parent_for_invalid_archive(self):
        invalid_archive = self.root / "invalid-source.zip"
        invalid_archive.write_bytes(b"not a zip archive")
        missing_parent = self.root / "not-created-until-validated"
        target = missing_parent / "restored"

        with self.assertRaises(BackupError):
            restore_backup(invalid_archive, target)

        self.assertFalse(missing_parent.exists())
        self.assertFalse(target.exists())

    def test_restore_does_not_replace_destination_created_before_publication(self):
        import therian_backup

        self.make_backup()
        target = self.root / "restore-race"
        original_publish = therian_backup._publish_directory_noreplace

        def create_destination_then_publish(staging, destination, *, parent_fd=None):
            # An empty destination directory is the dangerous POSIX case:
            # plain os.rename may replace it.
            destination.mkdir()
            original_publish(staging, destination, parent_fd=parent_fd)

        with patch(
            "therian_backup._publish_directory_noreplace",
            side_effect=create_destination_then_publish,
        ):
            with self.assertRaisesRegex(BackupError, "появился во время восстановления"):
                restore_backup(self.archive, target)

        self.assertTrue(target.is_dir())
        self.assertEqual(list(target.iterdir()), [])
        self.assertFalse(any(
            path.name.startswith(f".{target.name}.restore-")
            for path in self.root.iterdir()
        ))

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux descriptor-relative restore is required")
    @unittest.skipUnless(os.name == "posix", "POSIX held-parent cleanup is required")
    def test_cleanup_staging_falls_back_to_verified_path_if_parent_swapped_before_creation(self):
        parent = self.root / "cleanup-parent-before-staging"
        parent.mkdir()
        parent_fd = os.open(
            parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        )
        displaced = self.root / "displaced-cleanup-parent-before-staging"
        try:
            parent.rename(displaced)
            parent.mkdir()
            staging = parent / ".restore-staging"
            (staging / "nested").mkdir(parents=True)
            payload = staging / "nested" / "payload.txt"
            payload.write_text("owned staging", encoding="utf-8")
            info = staging.lstat()
            expected = (info.st_dev, info.st_ino)

            self.assertTrue(
                _cleanup_staging(staging, expected, held_parent_fd=parent_fd)
            )
            self.assertFalse(staging.exists())
            self.assertEqual(list(displaced.iterdir()), [])
        finally:
            os.close(parent_fd)
            shutil.rmtree(parent)
            shutil.rmtree(displaced)

    def test_restore_cleanup_uses_open_parent_after_parent_path_is_replaced(self):
        import therian_backup

        self.make_backup()
        parent = self.root / "restore-cleanup-parent"
        parent.mkdir()
        target = parent / "restored"
        displaced_parent = self.root / "displaced-cleanup-parent"

        def replace_parent_then_fail(staging, destination, *, parent_fd=None):
            self.assertIsNotNone(parent_fd)
            parent.rename(displaced_parent)
            parent.mkdir()
            raise OSError("simulated failure before directory publication")

        with patch(
            "therian_backup._publish_directory_noreplace",
            side_effect=replace_parent_then_fail,
        ):
            with self.assertRaisesRegex(OSError, "simulated failure before directory publication"):
                restore_backup(self.archive, target)

        self.assertFalse(target.exists())
        self.assertEqual(
            list(displaced_parent.glob(f".{target.name}.restore-*")),
            [],
        )
        self.assertEqual(list(displaced_parent.iterdir()), [])
        self.assertEqual(list(parent.iterdir()), [])
        shutil.rmtree(displaced_parent)
        shutil.rmtree(parent)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux descriptor-relative renameat2 is required")
    def test_restore_publication_stays_in_open_parent_when_path_is_replaced(self):
        import therian_backup

        self.make_backup()
        parent = self.root / "restore-parent"
        parent.mkdir()
        target = parent / "restored"
        displaced_parent = self.root / "displaced-restore-parent"
        original_publish = therian_backup._publish_directory_noreplace

        def replace_parent_then_publish(staging, destination, *, parent_fd=None):
            self.assertIsNotNone(parent_fd)
            parent.rename(displaced_parent)
            parent.mkdir()
            return original_publish(staging, destination, parent_fd=parent_fd)

        with patch(
            "therian_backup._publish_directory_noreplace",
            side_effect=replace_parent_then_publish,
        ):
            with self.assertRaisesRegex(BackupError, "путь родительского каталога изменён"):
                restore_backup(self.archive, target)

        published = displaced_parent / target.name
        self.assertEqual(
            (published / "world" / "level.dat").read_bytes(),
            b"world-state",
        )
        self.assertFalse(target.exists())
        self.assertEqual(
            list(displaced_parent.glob(f".{target.name}.restore-*")),
            [],
        )
        shutil.rmtree(displaced_parent)
        shutil.rmtree(parent)

    @unittest.skipUnless(sys.platform.startswith("linux"), "renameat2 is Linux-specific")
    def test_restore_publication_reports_filesystem_without_noreplace_support(self):
        import errno
        import therian_backup

        class FailedRenameAt2:
            argtypes = None
            restype = None

            def __call__(self, *_args):
                return -1

        staging = self.root / "staging-unsupported-filesystem"
        staging.mkdir()
        payload = staging / "payload.txt"
        payload.write_text("complete", encoding="utf-8")
        destination = self.root / "destination-unsupported-filesystem"
        fake_libc = type("FakeLibC", (), {})()
        fake_libc.renameat2 = FailedRenameAt2()

        with patch("therian_backup.ctypes.CDLL", return_value=fake_libc):
            with patch("therian_backup.ctypes.get_errno", return_value=errno.EOPNOTSUPP):
                with self.assertRaisesRegex(BackupError, "не поддерживает атомарную"):
                    therian_backup._publish_directory_noreplace(staging, destination)

        self.assertEqual(payload.read_text(encoding="utf-8"), "complete")
        self.assertFalse(destination.exists())

    @unittest.skipUnless(sys.platform.startswith("linux"), "renameat2 is Linux-specific")
    def test_restore_publication_maps_existing_destination_to_file_exists(self):
        import errno
        import therian_backup

        class FailedRenameAt2:
            argtypes = None
            restype = None

            def __call__(self, *_args):
                return -1

        staging = self.root / "staging-existing-destination"
        staging.mkdir()
        destination = self.root / "existing-destination"
        fake_libc = type("FakeLibC", (), {})()
        fake_libc.renameat2 = FailedRenameAt2()

        with patch("therian_backup.ctypes.CDLL", return_value=fake_libc):
            with patch("therian_backup.ctypes.get_errno", return_value=errno.EEXIST):
                with self.assertRaises(FileExistsError):
                    therian_backup._publish_directory_noreplace(staging, destination)

        self.assertTrue(staging.is_dir())
        self.assertFalse(destination.exists())

    def test_restore_publication_fails_closed_on_unsupported_platform(self):
        import therian_backup

        staging = self.root / "staging"
        staging.mkdir()
        (staging / "payload.txt").write_text("complete", encoding="utf-8")
        target = self.root / "target"

        with patch("therian_backup.sys.platform", "darwin"):
            with self.assertRaisesRegex(BackupError, "не реализована для платформы"):
                therian_backup._publish_directory_noreplace(staging, target)

        self.assertTrue((staging / "payload.txt").is_file())
        self.assertFalse(target.exists())

    def test_restore_refuses_existing_destination(self):
        self.make_backup()
        target = self.root / "existing"
        target.mkdir()
        with self.assertRaises(BackupError):
            restore_backup(self.archive, target)

    def test_restore_refuses_archive_symlink(self):
        self.make_backup()
        link = self.root / "restore-archive-link.zip"
        try:
            link.symlink_to(self.archive)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is not permitted in this environment")
        target = self.root / "must-not-exist"
        with self.assertRaises(BackupError):
            restore_backup(link, target)
        self.assertFalse(target.exists())

    def test_restore_refuses_broken_destination_symlink(self):
        self.make_backup()
        target = self.root / "restore-link"
        try:
            target.symlink_to(self.root / "missing-target", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is not permitted in this environment")
        with self.assertRaises(BackupError):
            restore_backup(self.archive, target)

    def test_verify_refuses_archive_symlink(self):
        self.make_backup()
        link = self.root / "backup-link.zip"
        try:
            link.symlink_to(self.archive)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is not permitted in this environment")
        with self.assertRaises(BackupError):
            verify_archive(link)

    def test_rejects_zip_member_larger_than_manifest_before_restore(self):
        payload = b"x" * (2 * 1024 * 1024)
        manifest = {
            "schema_version": 2,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 1,
            "directory_count": 0,
            "directories": [],
            "files": [{
                "path": "level.dat",
                "size": 1,
                "sha256": hashlib.sha256(b"x").hexdigest(),
                "mode": 0o644,
                "mtime_ns": 1,
            }],
        }
        archive = self.root / "oversized-member.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("level.dat", payload)
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))

        with self.assertRaisesRegex(BackupError, "Размер в ZIP и manifest"):
            verify_archive(archive)

        target = self.root / "must-not-be-created"
        with self.assertRaisesRegex(BackupError, "Размер в ZIP и manifest"):
            restore_backup(archive, target)
        self.assertFalse(target.exists())
        self.assertFalse(any(p.name.startswith(".must-not-be-created.restore-") for p in self.root.iterdir()))

    def test_rejects_nonempty_directory_zip_member(self):
        manifest = {
            "schema_version": 2,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 0,
            "directory_count": 1,
            "directories": [{"path": "world", "mode": 0o755, "mtime_ns": 1}],
            "files": [],
        }
        archive = self.root / "nonempty-directory.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("world/", b"unexpected")
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))
        with self.assertRaisesRegex(BackupError, "тип каталога"):
            verify_archive(archive)

    def test_verify_detects_sha256_mismatch(self):
        self.make_backup()
        tampered = self.root / "tampered.zip"
        with zipfile.ZipFile(self.archive, "r") as source, zipfile.ZipFile(tampered, "w") as target:
            for info in source.infolist():
                data = source.read(info)
                if info.filename == "world/level.dat":
                    data = b"tampered-world-state"
                target.writestr(info, data)
        with self.assertRaisesRegex(BackupError, "SHA-256"):
            verify_archive(tampered)

    def test_verify_and_restore_accept_uppercase_sha256_digest(self):
        payload = b"case-insensitive-digest"
        manifest = {
            "schema_version": 2,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 1,
            "directory_count": 0,
            "directories": [],
            "files": [{
                "path": "level.dat",
                "size": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest().upper(),
                "mode": 0o644,
                "mtime_ns": 1,
            }],
        }
        archive = self.root / "uppercase-digest.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("level.dat", payload)
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))

        self.assertEqual(verify_archive(archive)["file_count"], 1)
        restored = self.root / "uppercase-digest-restored"
        restore_backup(archive, restored)
        self.assertEqual((restored / "level.dat").read_bytes(), payload)

    def test_rejects_path_traversal(self):
        self.make_backup()
        bad_manifest = {
            "schema_version": 2,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 1,
            "directory_count": 0,
            "directories": [],
            "files": [{"path": "../escape.txt", "size": 1, "sha256": "0" * 64, "mode": 0o644, "mtime_ns": 1}],
        }
        bad_archive = self.root / "bad.zip"
        with zipfile.ZipFile(bad_archive, "w") as zf:
            zf.writestr("../escape.txt", b"x")
            zf.writestr(MANIFEST_NAME, json.dumps(bad_manifest))
        with self.assertRaises(BackupError):
            verify_archive(bad_archive)

        bad_dot_archive = self.root / "bad-dot.zip"
        bad_manifest["files"][0]["path"] = "world/./level.dat"
        with zipfile.ZipFile(bad_dot_archive, "w") as zf:
            zf.writestr("world/level.dat", b"x")
            zf.writestr(MANIFEST_NAME, json.dumps(bad_manifest))
        with self.assertRaises(BackupError):
            verify_archive(bad_dot_archive)

    def test_rejects_windows_reserved_device_path(self):
        bad_manifest = {
            "schema_version": 2,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 1,
            "directory_count": 0,
            "directories": [],
            "files": [{"path": "plugins/NUL.txt", "size": 1, "sha256": "0" * 64, "mode": 0o644, "mtime_ns": 1}],
        }
        bad_archive = self.root / "windows-device.zip"
        with zipfile.ZipFile(bad_archive, "w") as zf:
            zf.writestr("plugins/NUL.txt", b"x")
            zf.writestr(MANIFEST_NAME, json.dumps(bad_manifest))
        with self.assertRaises(BackupError):
            verify_archive(bad_archive)


    def test_rejects_casefolded_reserved_manifest_filename(self):
        for path in (
            "therian_backup_manifest.json",
            "Therian_Backup_Manifest.JSON",
        ):
            with self.subTest(path=path), self.assertRaisesRegex(
                BackupError, "Имя manifest зарезервировано"
            ):
                _safe_relative_path(path)

    def test_rejects_windows_invalid_characters_and_extended_device_names(self):
        invalid_paths = (
            "plugins/bad?name.yml",
            "plugins/bad*name.yml",
            "plugins/bad<name>.yml",
            "plugins/bad|name.yml",
            'plugins/bad"name.yml',
            "plugins/control\x1fname.yml",
            "plugins/COM¹.log",
            "plugins/LPT³",
            "plugins/CONIN$.txt",
        )
        for path in invalid_paths:
            with self.subTest(path=path), self.assertRaises(BackupError):
                _safe_relative_path(path)

    def test_refuses_symlink_output_path(self):
        target = self.root / "actual-target.zip"
        target.write_bytes(b"do-not-overwrite")
        link = self.root / "backup-link.zip"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is not permitted in this environment")
        with self.assertRaisesRegex(BackupError, "символической ссылкой"):
            create_backup(self.source, link, [], server_stopped=True)
        self.assertEqual(target.read_bytes(), b"do-not-overwrite")

    def test_rejects_case_insensitive_path_collision(self):
        manifest = {
            "schema_version": 2,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 2,
            "directory_count": 0,
            "directories": [],
            "files": [
                {"path": "World.dat", "size": 1, "sha256": "0" * 64, "mode": 0o644, "mtime_ns": 1},
                {"path": "world.dat", "size": 1, "sha256": "0" * 64, "mode": 0o644, "mtime_ns": 1},
            ],
        }
        archive = self.root / "case-collision.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("World.dat", b"a")
            zf.writestr("world.dat", b"b")
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))
        with self.assertRaisesRegex(BackupError, "без учёта регистра"):
            verify_archive(archive)

    def test_rejects_case_collision_in_parent_directory_component(self):
        manifest = {
            "schema_version": 2,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 1,
            "directory_count": 2,
            "directories": [
                {"path": "Plugins", "mode": 0o755, "mtime_ns": 1},
                {"path": "plugins/data", "mode": 0o755, "mtime_ns": 1},
            ],
            "files": [
                {"path": "plugins/data/config.yml", "size": 1, "sha256": hashlib.sha256(b"x").hexdigest(), "mode": 0o644, "mtime_ns": 1},
            ],
        }
        archive = self.root / "parent-case-collision.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("Plugins/", b"")
            zf.writestr("plugins/data/", b"")
            zf.writestr("plugins/data/config.yml", b"x")
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))
        with self.assertRaisesRegex(BackupError, "без учёта регистра"):
            verify_archive(archive)

    def test_rejects_unicode_normalization_collision_in_path_component(self):
        composed = "caf\u00e9"
        decomposed = "cafe\u0301"
        manifest = {
            "schema_version": 2,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 0,
            "directory_count": 2,
            "directories": [
                {"path": composed, "mode": 0o755, "mtime_ns": 1},
                {"path": decomposed, "mode": 0o755, "mtime_ns": 1},
            ],
            "files": [],
        }
        archive = self.root / "unicode-normalization-collision.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr(composed + "/", b"")
            zf.writestr(decomposed + "/", b"")
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))
        with self.assertRaisesRegex(BackupError, "без учёта регистра"):
            verify_archive(archive)

    def test_rejects_missing_parent_directory_entry(self):
        manifest = {
            "schema_version": 2,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 1,
            "directory_count": 0,
            "directories": [],
            "files": [
                {"path": "world/level.dat", "size": 1, "sha256": "0" * 64, "mode": 0o644, "mtime_ns": 1},
            ],
        }
        archive = self.root / "missing-parent.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("world/level.dat", b"x")
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))
        with self.assertRaisesRegex(BackupError, "родительский каталог"):
            verify_archive(archive)
    def test_restores_legacy_schema_v1_archive_with_inferred_parent_directories(self):
        legacy = self.root / "legacy-v1.zip"
        payload = b"legacy-world"
        manifest = {
            "schema_version": 1,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "file_count": 1,
            "files": [{
                "path": "world/level.dat",
                "size": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }],
        }
        with zipfile.ZipFile(legacy, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("world/level.dat", payload)
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))
        target = self.root / "legacy-restored"
        restore_backup(legacy, target)
        self.assertEqual((target / "world" / "level.dat").read_bytes(), payload)
        self.assertTrue((target / "world").is_dir())
    def test_rejects_legacy_file_used_as_parent_directory(self):
        payload = b"file"
        nested_payload = b"nested"
        manifest = {
            "schema_version": 1,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "file_count": 2,
            "files": [
                {"path": "world", "size": len(payload), "sha256": hashlib.sha256(payload).hexdigest()},
                {"path": "world/level.dat", "size": len(nested_payload), "sha256": hashlib.sha256(nested_payload).hexdigest()},
            ],
        }
        archive = self.root / "legacy-file-directory-conflict.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("world", payload)
            zf.writestr("world/level.dat", nested_payload)
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))
        with self.assertRaisesRegex(BackupError, "одновременно используется как каталог"):
            verify_archive(archive)

    def test_prune_is_dry_run_by_default_and_deletes_only_verified_old_archives(self):
        backup_dir = self.root / "retention"
        backup_dir.mkdir()
        archives = [backup_dir / f"backup-{index}.zip" for index in range(3)]
        for archive in archives:
            create_backup(self.source, archive, [], server_stopped=True)
            time.sleep(0.02)
        (backup_dir / "broken.zip").write_bytes(b"not-a-zip")

        preview = prune_backups(backup_dir, keep=1, apply=False)
        self.assertEqual(preview["verified_count"], 3)
        self.assertEqual(len(preview["would_remove"]), 2)
        self.assertEqual(preview["removed"], [])
        self.assertTrue(all(path.exists() for path in archives))

        result = prune_backups(backup_dir, keep=1, apply=True)
        self.assertEqual(len(result["removed"]), 2)
        self.assertEqual(len(result["kept"]), 1)
        self.assertTrue(any(name == "broken.zip" for name in result["skipped"]))
        self.assertEqual(sum(path.exists() for path in archives), 1)
        self.assertTrue((backup_dir / "broken.zip").exists())

    @unittest.skipUnless(os.name == "posix", "POSIX directory descriptors are required")
    def test_prune_preserves_fstat_error_if_directory_fd_close_also_fails(self):
        backup_dir = self.root / "retention-fstat-close-error"
        backup_dir.mkdir()
        original_open = os.open
        original_fstat = os.fstat
        original_close = os.close
        opened_descriptors = set()
        close_attempts = []

        def capture_directory_fd(path, flags, *args, **kwargs):
            descriptor = original_open(path, flags, *args, **kwargs)
            if Path(path) == backup_dir.resolve() and kwargs.get("dir_fd") is None:
                opened_descriptors.add(descriptor)
            return descriptor

        def fail_directory_fstat(descriptor):
            if descriptor in opened_descriptors:
                raise OSError("simulated prune directory fstat failure")
            return original_fstat(descriptor)

        def close_then_report_error(descriptor):
            if descriptor in opened_descriptors:
                close_attempts.append(descriptor)
                original_close(descriptor)
                raise OSError("simulated ambiguous prune directory close failure")
            return original_close(descriptor)

        with patch("therian_backup.os.open", side_effect=capture_directory_fd):
            with patch("therian_backup.os.fstat", side_effect=fail_directory_fstat):
                with patch("therian_backup.os.close", side_effect=close_then_report_error):
                    with self.assertRaisesRegex(
                        BackupError, "Не удалось безопасно открыть каталог резервных копий: "
                        "simulated prune directory fstat failure"
                    ):
                        prune_backups(backup_dir, keep=1, apply=True)

        self.assertEqual(len(opened_descriptors), 1)
        self.assertEqual(close_attempts, list(opened_descriptors))
        for descriptor in opened_descriptors:
            with self.assertRaises(OSError):
                original_fstat(descriptor)
        self.assertEqual(list(backup_dir.iterdir()), [])

    @unittest.skipUnless(os.name == "nt", "Windows path-based prune fallback")
    def test_prune_aborts_if_backup_directory_is_replaced_during_listing(self):
        backup_dir = self.root / "retention-directory-race"
        backup_dir.mkdir()
        archive = backup_dir / "old.zip"
        create_backup(self.source, archive, [], server_stopped=True)
        external = self.root / "external-backups"
        external.mkdir()
        external_archive = external / "external.zip"
        external_archive.write_bytes(b"external data")
        moved_directory = self.root / "retention-original"
        original_iterdir = Path.iterdir
        replaced = False

        def replace_before_listing(path):
            nonlocal replaced
            if path == backup_dir and not replaced:
                replaced = True
                backup_dir.rename(moved_directory)
                try:
                    backup_dir.symlink_to(external, target_is_directory=True)
                except (OSError, NotImplementedError) as exc:
                    self.skipTest(f"Directory symlink creation is unavailable: {exc}")
            return original_iterdir(path)

        with patch.object(Path, "iterdir", autospec=True, side_effect=replace_before_listing):
            with self.assertRaisesRegex(BackupError, "Каталог резервных копий был заменён"):
                prune_backups(backup_dir, keep=1, apply=True)

        self.assertTrue(replaced)
        self.assertTrue((moved_directory / "old.zip").is_file())
        self.assertEqual(external_archive.read_bytes(), b"external data")

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative prune is required")
    def test_prune_aborts_if_backup_directory_is_replaced_during_descriptor_listing(self):
        backup_dir = self.root / "retention-descriptor-directory-race"
        backup_dir.mkdir()
        archive = backup_dir / "old.zip"
        create_backup(self.source, archive, [], server_stopped=True)
        external = self.root / "external-descriptor-backups"
        external.mkdir()
        external_archive = external / "external.zip"
        external_archive.write_bytes(b"external data")
        moved_directory = self.root / "retention-descriptor-original"
        original_open = os.open
        original_scandir = os.scandir
        opened_backup_fds = set()
        replaced = False

        def capture_backup_directory(path, flags, *args, **kwargs):
            descriptor = original_open(path, flags, *args, **kwargs)
            if Path(path) == backup_dir.resolve() and kwargs.get("dir_fd") is None:
                opened_backup_fds.add(descriptor)
            return descriptor

        def replace_before_descriptor_listing(path):
            nonlocal replaced
            if isinstance(path, int) and path in opened_backup_fds and not replaced:
                replaced = True
                backup_dir.rename(moved_directory)
                try:
                    backup_dir.symlink_to(external, target_is_directory=True)
                except (OSError, NotImplementedError) as exc:
                    self.skipTest(f"Directory symlink creation is unavailable: {exc}")
            return original_scandir(path)

        with patch("therian_backup.os.open", side_effect=capture_backup_directory):
            with patch("therian_backup.os.scandir", side_effect=replace_before_descriptor_listing):
                with self.assertRaisesRegex(
                    BackupError, "Каталог резервных копий был заменён"
                ):
                    prune_backups(backup_dir, keep=1, apply=True)

        self.assertTrue(replaced)
        self.assertTrue((moved_directory / "old.zip").is_file())
        self.assertEqual(external_archive.read_bytes(), b"external data")
        backup_dir.unlink()
        shutil.rmtree(moved_directory)
        shutil.rmtree(external)

    def test_prune_reports_directory_replacement_when_archive_verification_fails(self):
        import therian_backup

        backup_dir = self.root / "retention-final-candidate-directory-race"
        backup_dir.mkdir()
        archive = backup_dir / "old.zip"
        create_backup(self.source, archive, [], server_stopped=True)
        moved_directory = self.root / "retention-original-before-failed-verification"

        def replace_directory_then_fail(_candidate, **_kwargs):
            backup_dir.rename(moved_directory)
            backup_dir.mkdir()
            (backup_dir / "replacement.txt").write_text(
                "foreign replacement directory", encoding="utf-8"
            )
            raise BackupError("simulated archive verification failure")

        with patch(
            "therian_backup.verify_archive",
            side_effect=replace_directory_then_fail,
        ):
            with self.assertRaisesRegex(
                BackupError, "Каталог резервных копий был заменён во время ротации"
            ):
                prune_backups(backup_dir, keep=1, apply=False)

        self.assertTrue((moved_directory / "old.zip").is_file())
        self.assertEqual(
            (backup_dir / "replacement.txt").read_text(encoding="utf-8"),
            "foreign replacement directory",
        )
        self.assertEqual(list(moved_directory.iterdir()), [moved_directory / "old.zip"])

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative prune is required")
    def test_prune_unlinks_only_from_original_directory_if_path_is_replaced_at_unlink(self):
        backup_dir = self.root / "retention-descriptor-unlink-race"
        backup_dir.mkdir()
        older = backup_dir / "backup-old.zip"
        newer = backup_dir / "backup-new.zip"
        create_backup(self.source, older, [], server_stopped=True)
        time.sleep(0.03)
        create_backup(self.source, newer, [], server_stopped=True)
        moved_directory = self.root / "retention-descriptor-before-unlink"
        replacement_payload = b"foreign archive must remain"
        original_open = os.open
        original_prune = _unlink_verified_archive_at
        opened_backup_fds = set()
        replaced = False

        def capture_backup_directory(path, flags, *args, **kwargs):
            descriptor = original_open(path, flags, *args, **kwargs)
            if Path(path) == backup_dir.resolve() and kwargs.get("dir_fd") is None:
                opened_backup_fds.add(descriptor)
            return descriptor

        def replace_path_before_relative_prune(name, directory_fd, expected_identity):
            nonlocal replaced
            if (
                directory_fd in opened_backup_fds
                and name == older.name
                and not replaced
            ):
                replaced = True
                backup_dir.rename(moved_directory)
                backup_dir.mkdir()
                (backup_dir / older.name).write_bytes(replacement_payload)
            return original_prune(name, directory_fd, expected_identity)

        with patch("therian_backup.os.open", side_effect=capture_backup_directory):
            with patch("therian_backup._unlink_verified_archive_at", side_effect=replace_path_before_relative_prune):
                result = prune_backups(backup_dir, keep=1, apply=True)

        self.assertTrue(replaced)
        self.assertIn(older.name, result["removed"])
        self.assertFalse((moved_directory / older.name).exists())
        self.assertTrue((moved_directory / newer.name).is_file())
        self.assertEqual((backup_dir / older.name).read_bytes(), replacement_payload)
        shutil.rmtree(backup_dir)
        shutil.rmtree(moved_directory)

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative prune is required")
    def test_prune_restores_last_moment_archive_replacement_instead_of_deleting_it(self):
        backup_dir = self.root / "retention-quarantine-race"
        backup_dir.mkdir()
        older = backup_dir / "backup-old.zip"
        newer = backup_dir / "backup-new.zip"
        create_backup(self.source, older, [], server_stopped=True)
        time.sleep(0.03)
        create_backup(self.source, newer, [], server_stopped=True)
        replacement = backup_dir / "replacement-payload.tmp"
        replacement_payload = b"foreign replacement must survive"
        replacement.write_bytes(replacement_payload)
        original_rename = _rename_entry_noreplace_at
        replaced = False

        def replace_before_quarantine(source_name, destination_name, directory_fd):
            nonlocal replaced
            if source_name == older.name and not replaced:
                replaced = True
                os.replace(replacement, older)
            return original_rename(source_name, destination_name, directory_fd)

        with patch(
            "therian_backup._rename_entry_noreplace_at",
            side_effect=replace_before_quarantine,
        ):
            result = prune_backups(backup_dir, keep=1, apply=True)

        self.assertTrue(replaced)
        self.assertNotIn(older.name, result["removed"])
        self.assertIn(older.name, result["skipped"])
        self.assertEqual(older.read_bytes(), replacement_payload)
        self.assertFalse(list(backup_dir.glob(".therian-prune-*.tmp")))

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative prune is required")
    def test_prune_preserves_archive_modified_in_place_before_quarantine(self):
        backup_dir = self.root / "retention-quarantine-modified"
        backup_dir.mkdir()
        older = backup_dir / "backup-old.zip"
        newer = backup_dir / "backup-new.zip"
        create_backup(self.source, older, [], server_stopped=True)
        time.sleep(0.03)
        create_backup(self.source, newer, [], server_stopped=True)
        original_rename = _rename_entry_noreplace_at
        modified = False

        def modify_before_quarantine(source_name, destination_name, directory_fd):
            nonlocal modified
            if source_name == older.name and not modified:
                modified = True
                with older.open("ab") as stream:
                    stream.write(b"external mutation")
            return original_rename(source_name, destination_name, directory_fd)

        with patch(
            "therian_backup._rename_entry_noreplace_at",
            side_effect=modify_before_quarantine,
        ):
            result = prune_backups(backup_dir, keep=1, apply=True)

        self.assertTrue(modified)
        self.assertNotIn(older.name, result["removed"])
        self.assertIn(older.name, result["skipped"])
        self.assertTrue(older.read_bytes().endswith(b"external mutation"))
        self.assertFalse(list(backup_dir.glob(".therian-prune-*.tmp")))

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative prune is required")
    def test_prune_restores_verified_archive_if_quarantine_unlink_fails(self):
        backup_dir = self.root / "retention-quarantine-unlink-error"
        backup_dir.mkdir()
        older = backup_dir / "backup-old.zip"
        newer = backup_dir / "backup-new.zip"
        create_backup(self.source, older, [], server_stopped=True)
        time.sleep(0.03)
        create_backup(self.source, newer, [], server_stopped=True)
        expected = older.read_bytes()
        original_unlink = os.unlink

        def fail_quarantine_unlink(name, *args, **kwargs):
            if isinstance(name, str) and name.startswith(".therian-prune-"):
                raise OSError("simulated quarantine unlink failure")
            return original_unlink(name, *args, **kwargs)

        with patch("therian_backup.os.unlink", side_effect=fail_quarantine_unlink):
            result = prune_backups(backup_dir, keep=1, apply=True)

        self.assertNotIn(older.name, result["removed"])
        self.assertIn(older.name, result["skipped"])
        self.assertEqual(older.read_bytes(), expected)
        self.assertFalse(list(backup_dir.glob(".therian-prune-*.tmp")))

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative prune is required")
    def test_prune_surfaces_quarantine_name_if_archive_cannot_be_restored(self):
        backup_dir = self.root / "retention-quarantine-restore-failure"
        backup_dir.mkdir()
        older = backup_dir / "backup-old.zip"
        newer = backup_dir / "backup-new.zip"
        create_backup(self.source, older, [], server_stopped=True)
        time.sleep(0.03)
        create_backup(self.source, newer, [], server_stopped=True)
        expected = older.read_bytes()
        original_rename = _rename_entry_noreplace_at
        original_unlink = os.unlink
        rename_calls = 0

        def fail_restore_rename(source_name, destination_name, directory_fd):
            nonlocal rename_calls
            rename_calls += 1
            if rename_calls == 2:
                raise OSError("simulated quarantine restore failure")
            return original_rename(source_name, destination_name, directory_fd)

        def fail_quarantine_unlink(name, *args, **kwargs):
            if isinstance(name, str) and name.startswith(".therian-prune-"):
                raise OSError("simulated quarantine unlink failure")
            return original_unlink(name, *args, **kwargs)

        with patch(
            "therian_backup._rename_entry_noreplace_at",
            side_effect=fail_restore_rename,
        ):
            with patch("therian_backup.os.unlink", side_effect=fail_quarantine_unlink):
                with self.assertRaisesRegex(
                    BackupQuarantineError, "объект оставлен в карантине"
                ) as caught:
                    prune_backups(backup_dir, keep=1, apply=True)

        quarantine_name = next(
            token for token in str(caught.exception).split()
            if token.startswith(".therian-prune-")
        ).rstrip(",.;")
        quarantine = backup_dir / quarantine_name
        self.assertEqual(quarantine.read_bytes(), expected)
        self.assertFalse(older.exists())
        quarantine.unlink()

    def test_prune_skips_archive_replaced_during_verification(self):
        backup_dir = self.root / "retention-race"
        backup_dir.mkdir()
        archives = [backup_dir / f"backup-{index}.zip" for index in range(2)]
        for archive in archives:
            create_backup(self.source, archive, [], server_stopped=True)
            time.sleep(0.02)

        replacement = backup_dir / "replacement.zip"
        replacement.write_bytes(b"do not delete replacement")
        original_verify = verify_archive
        replaced = False

        def verify_then_replace(candidate, **kwargs):
            nonlocal replaced
            manifest = original_verify(candidate, **kwargs)
            if candidate == archives[0] and not replaced:
                os.replace(replacement, candidate)
                replaced = True
            return manifest

        with patch("therian_backup.verify_archive", side_effect=verify_then_replace):
            result = prune_backups(backup_dir, keep=1, apply=True)

        self.assertTrue(replaced)
        self.assertEqual(result["removed"], [])
        self.assertIn(archives[0].name, result["skipped"])
        self.assertEqual(archives[0].read_bytes(), b"do not delete replacement")

    def test_prune_apply_fails_closed_on_windows_without_handle_relative_unlink(self):
        backup_dir = self.root / "windows-retention"
        backup_dir.mkdir()
        archive = backup_dir / "backup.zip"
        create_backup(self.source, archive, [], server_stopped=True)

        with patch("therian_backup.sys.platform", "win32"):
            with self.assertRaisesRegex(
                BackupError, "handle-relative удаление файлов ещё не реализовано"
            ):
                prune_backups(backup_dir, keep=1, apply=True)

        self.assertTrue(archive.is_file())
        self.assertEqual(verify_archive(archive)["schema_version"], 2)

    def test_prune_requires_at_least_one_backup_to_keep(self):
        backup_dir = self.root / "retention"
        backup_dir.mkdir()
        with self.assertRaises(BackupError):
            prune_backups(backup_dir, keep=0, apply=True)
    def test_manifest_decompressed_size_is_bounded_even_if_zip_size_lies(self):
        class OversizedManifestArchive:
            def __init__(self):
                self.info = zipfile.ZipInfo(MANIFEST_NAME)
                self.info.file_size = 1

            def infolist(self):
                return [self.info]

            def open(self, info, mode):
                self.asserted_info = info
                return io.BytesIO(b"x" * 9)

        archive = OversizedManifestArchive()
        with patch("therian_backup.MAX_MANIFEST_BYTES", 8):
            with self.assertRaisesRegex(BackupError, "превышает допустимый размер после распаковки"):
                _read_manifest(archive)

    def test_verify_rejects_truncated_zip_central_directory(self):
        self.make_backup()
        truncated = self.root / "truncated-central-directory.zip"
        data = self.archive.read_bytes()
        truncated.write_bytes(data[:-12])

        with self.assertRaisesRegex(BackupError, "Некорректный ZIP-архив"):
            verify_archive(truncated)

        target = self.root / "truncated-restore"
        with self.assertRaises(BackupError):
            restore_backup(truncated, target)
        self.assertFalse(target.exists())
        self.assertFalse(any(p.name.startswith(f".{target.name}.restore-") for p in self.root.iterdir()))

    def test_verify_rejects_payload_crc_corruption(self):
        payload = b"payload-for-crc-validation"
        manifest = {
            "schema_version": 2,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 1,
            "directory_count": 0,
            "directories": [],
            "files": [{
                "path": "world.dat",
                "size": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
                "mode": 0o644,
                "mtime_ns": 1,
            }],
        }
        archive_path = self.root / "crc-corrupt.zip"
        with zipfile.ZipFile(archive_path, "w") as zf:
            info = zipfile.ZipInfo("world.dat")
            info.compress_type = zipfile.ZIP_STORED
            zf.writestr(info, payload)
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))
        with zipfile.ZipFile(archive_path, "r") as zf:
            info = zf.getinfo("world.dat")
        data_offset = info.header_offset + 30 + len(info.filename.encode("utf-8")) + len(info.extra)
        with archive_path.open("r+b") as stream:
            stream.seek(data_offset)
            original = stream.read(1)
            stream.seek(data_offset)
            stream.write(bytes([original[0] ^ 0x01]))

        with self.assertRaisesRegex(BackupError, "Не удалось проверить содержимое ZIP-архива"):
            verify_archive(archive_path)

        target = self.root / "crc-corrupt-restore"
        with self.assertRaisesRegex(BackupError, "Не удалось проверить содержимое ZIP-архива"):
            restore_backup(archive_path, target)
        self.assertFalse(target.exists())
        self.assertFalse(any(p.name.startswith(f".{target.name}.restore-") for p in self.root.iterdir()))

    def test_open_zip_archive_closes_stream_when_open_is_interrupted(self):
        self.make_backup()
        opened_streams = []
        original_fdopen = os.fdopen

        def capture_stream(*args, **kwargs):
            stream = original_fdopen(*args, **kwargs)
            opened_streams.append(stream)
            return stream

        with patch("therian_backup.os.fdopen", side_effect=capture_stream):
            with patch(
                "therian_backup.zipfile.ZipFile",
                side_effect=KeyboardInterrupt("simulated interruption during ZIP open"),
            ):
                with self.assertRaises(KeyboardInterrupt):
                    verify_archive(self.archive)

        self.assertEqual(len(opened_streams), 1)
        self.assertTrue(opened_streams[0].closed)

    def test_verify_archive_converts_central_directory_read_oserror(self):
        self.make_backup()
        with patch(
            "therian_backup.zipfile.ZipFile",
            side_effect=OSError("simulated central directory read failure"),
        ):
            with self.assertRaisesRegex(BackupError, "Некорректный ZIP-архив"):
                verify_archive(self.archive)

    def test_verify_archive_converts_member_read_oserror_to_backup_error(self):
        self.make_backup()
        with patch(
            "therian_backup._hash_stream",
            side_effect=OSError("simulated storage read failure"),
        ):
            with self.assertRaisesRegex(BackupError, "Не удалось проверить содержимое ZIP-архива"):
                verify_archive(self.archive)

    def test_rejects_unlisted_archive_entry(self):
        self.make_backup()
        bad_archive = self.root / "extra.zip"
        with zipfile.ZipFile(self.archive) as src, zipfile.ZipFile(bad_archive, "w") as dst:
            for name in src.namelist():
                dst.writestr(name, src.read(name))
            dst.writestr("unexpected.txt", b"extra")
        with self.assertRaises(BackupError):
            verify_archive(bad_archive)

    def test_rejects_missing_invalid_or_noncanonical_created_utc(self):
        invalid_values = (
            "not-a-timestamp",
            "2026-12-22T00:00:00",
            "2026-12-22 00:00:00Z",
            "2026-12-22T00:00Z",
            "2026-12-22T00:00:00z",
            "2026-12-22T03:00:00+03:00",
            123,
            None,
        )
        for index, value in enumerate(invalid_values):
            manifest = {
                "schema_version": 2,
                "created_utc": value,
                "source_directory_name": "server",
                "root_metadata": {"mode": 0o755, "mtime_ns": 1},
                "file_count": 0,
                "directory_count": 0,
                "directories": [],
                "files": [],
            }
            archive = self.root / f"invalid-created-utc-{index}.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr(MANIFEST_NAME, json.dumps(manifest))
            with self.subTest(created_utc=value), self.assertRaisesRegex(BackupError, "created_utc"):
                verify_archive(archive)

        missing_manifest = {
            "schema_version": 2,
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 0,
            "directory_count": 0,
            "directories": [],
            "files": [],
        }
        archive = self.root / "missing-created-utc.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr(MANIFEST_NAME, json.dumps(missing_manifest))
        with self.assertRaisesRegex(BackupError, "created_utc"):
            verify_archive(archive)

    def test_accepts_canonical_and_legacy_utc_created_utc(self):
        for index, value in enumerate((
            "2026-12-22T00:00:00Z",
            "2026-12-22T00:00:00.123456Z",
            "2026-12-22T00:00:00+00:00",
        )):
            manifest = {
                "schema_version": 2,
                "created_utc": value,
                "source_directory_name": "server",
                "root_metadata": {"mode": 0o755, "mtime_ns": 1},
                "file_count": 0,
                "directory_count": 0,
                "directories": [],
                "files": [],
            }
            archive = self.root / f"canonical-created-utc-{index}.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr(MANIFEST_NAME, json.dumps(manifest))
            self.assertEqual(verify_archive(archive)["created_utc"], value)

    def test_backup_emits_canonical_utc_timestamp(self):
        self.make_backup()
        with zipfile.ZipFile(self.archive) as zf:
            manifest = json.loads(zf.read(MANIFEST_NAME))
        timestamp = manifest["created_utc"]
        self.assertTrue(timestamp.endswith("Z"))
        self.assertNotIn("+", timestamp)
        self.assertEqual(
            datetime.fromisoformat(timestamp[:-1] + "+00:00").utcoffset().total_seconds(),
            0,
        )

    def test_rejects_nonstandard_zip_compression_methods(self):
        payload = b"compression-method-rejection"
        manifest = {
            "schema_version": 2,
            "created_utc": "2026-12-22T00:00:00+00:00",
            "source_directory_name": "server",
            "root_metadata": {"mode": 0o755, "mtime_ns": 1},
            "file_count": 1,
            "directory_count": 0,
            "directories": [],
            "files": [{
                "path": "level.dat",
                "size": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
                "mode": 0o644,
                "mtime_ns": 1,
            }],
        }
        methods = []
        if hasattr(zipfile, "ZIP_BZIP2"):
            methods.append(zipfile.ZIP_BZIP2)
        if hasattr(zipfile, "ZIP_LZMA"):
            methods.append(zipfile.ZIP_LZMA)
        for method in methods:
            archive = self.root / f"unsupported-compression-{method}.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("level.dat", payload, compress_type=method)
                zf.writestr(MANIFEST_NAME, json.dumps(manifest), compress_type=zipfile.ZIP_DEFLATED)
            with self.subTest(compression=method), self.assertRaisesRegex(BackupError, "метод сжатия ZIP"):
                verify_archive(archive)
            target = self.root / f"unsupported-compression-restored-{method}"
            with self.subTest(restore_compression=method), self.assertRaisesRegex(BackupError, "метод сжатия ZIP"):
                restore_backup(archive, target)
            self.assertFalse(target.exists())
            self.assertFalse(any(p.name.startswith(f".{target.name}.restore-") for p in self.root.iterdir()))


if __name__ == "__main__":
    unittest.main()
