import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from therian_diagnostics import (
    DiagnosticsError,
    collect_report,
    write_report,
    _java_version,
    _require_path_identity,
)


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_path_identity_rejects_unavailable_file_index(self):
        with self.assertRaisesRegex(
            DiagnosticsError, "не предоставляет устойчивый идентификатор"
        ):
            _require_path_identity(
                SimpleNamespace(st_dev=7, st_ino=0),
                "каталог сервера",
            )

    def test_path_identity_returns_device_and_file_index(self):
        self.assertEqual(
            _require_path_identity(
                SimpleNamespace(st_dev=7, st_ino=1234),
                "каталог сервера",
            ),
            (7, 1234),
        )

    @patch("therian_diagnostics.subprocess.run", side_effect=FileNotFoundError("java not found"))
    def test_java_version_reports_missing_runtime(self, _run):
        self.assertEqual(_java_version(), {"available": False, "version_lines": []})

    @patch(
        "therian_diagnostics.subprocess.run",
        return_value=subprocess.CompletedProcess(
            ["java", "-version"], 0, "", "openjdk version 21"
        ),
    )
    def test_java_version_requests_replacement_for_decode_errors(self, run):
        self.assertEqual(
            _java_version(),
            {"available": True, "version_lines": ["openjdk version 21"]},
        )
        run.assert_called_once_with(
            ["java", "-version"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=5,
            check=False,
        )

    @patch("therian_diagnostics.subprocess.run", side_effect=PermissionError("java execution denied"))
    def test_java_version_reports_execution_error_without_aborting(self, _run):
        self.assertEqual(_java_version(), {"available": None, "version_lines": []})

    @patch(
        "therian_diagnostics.subprocess.run",
        side_effect=subprocess.TimeoutExpired(["java", "-version"], 5),
    )
    def test_java_version_reports_timeout_without_aborting(self, _run):
        self.assertEqual(_java_version(), {"available": None, "version_lines": []})

    @patch("therian_diagnostics._java_version", return_value={"available": False, "version_lines": []})
    def test_report_contains_minimal_host_data(self, _java):
        report = collect_report()
        self.assertEqual(report["schema_version"], 1)
        self.assertIn("logical_cpu_count", report["host"])
        self.assertNotIn("environment", report)
        self.assertNotIn("hostname", report)
        self.assertNotIn("server_storage", report)
        self.assertNotIn("tcp_probe", report)

    @patch("therian_diagnostics._java_version", return_value={"available": True, "version_lines": ["openjdk version 21"]})
    def test_server_storage_report_does_not_include_path(self, _java):
        server = self.root / "server"
        server.mkdir()
        report = collect_report(server)
        self.assertTrue(report["server_storage"]["directory_accessible"])
        self.assertIn("disk_free_bytes", report["server_storage"])
        self.assertNotIn(str(server), json.dumps(report))

    def test_rejects_server_path_that_is_a_regular_file(self):
        server_file = self.root / "server-file"
        server_file.write_text("not a directory", encoding="utf-8")
        with self.assertRaisesRegex(DiagnosticsError, "обычным каталогом"):
            collect_report(server_file)

    def test_detects_server_directory_replacement_during_collection(self):
        server = self.root / "server"
        server.mkdir()
        moved_server = self.root / "server-original"
        original_disk_usage = shutil.disk_usage

        def replace_server_directory(_path):
            server.rename(moved_server)
            server.mkdir()
            return original_disk_usage(moved_server)

        with patch("therian_diagnostics.shutil.disk_usage", side_effect=replace_server_directory):
            with self.assertRaisesRegex(DiagnosticsError, "Каталог сервера был заменён"):
                collect_report(server)


    @patch("therian_diagnostics._java_version", return_value={"available": False, "version_lines": []})
    @patch("therian_diagnostics.shutil.disk_usage", side_effect=PermissionError("disk usage denied"))
    def test_disk_usage_failure_is_reported_as_diagnostics_error(self, _disk_usage, _java):
        server = self.root / "server"
        server.mkdir()
        with self.assertRaisesRegex(DiagnosticsError, "дискового пространства"):
            collect_report(server)


    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative inventory is required")
    def test_plugin_inventory_closes_server_fd_when_plugins_fd_close_fails(self):
        server = self.root / "server"
        plugins = server / "plugins"
        plugins.mkdir(parents=True)
        (plugins / "THERIAN-Core.jar").write_bytes(b"plugin")
        original_open = os.open
        original_close = os.close
        original_fstat = os.fstat
        descriptors = {}
        close_attempts = []

        def capture_descriptors(path, flags, *args, **kwargs):
            descriptor = original_open(path, flags, *args, **kwargs)
            if Path(path) == server:
                descriptors["server"] = descriptor
            elif path == "plugins" and kwargs.get("dir_fd") is not None:
                descriptors["plugins"] = descriptor
            return descriptor

        def fail_after_plugins_close(descriptor):
            close_attempts.append(descriptor)
            original_close(descriptor)
            if descriptor == descriptors.get("plugins"):
                raise OSError("simulated ambiguous plugins descriptor close")

        with patch("therian_diagnostics.os.open", side_effect=capture_descriptors):
            with patch("therian_diagnostics.os.close", side_effect=fail_after_plugins_close):
                with self.assertRaisesRegex(
                    DiagnosticsError, "Не удалось закрыть дескриптор каталога"
                ):
                    collect_report(server)

        self.assertEqual(set(descriptors), {"server", "plugins"})
        self.assertEqual(
            close_attempts,
            [descriptors["plugins"], descriptors["server"]],
        )
        for descriptor in descriptors.values():
            with self.assertRaises(OSError):
                original_fstat(descriptor)

    def test_plugin_inventory_lists_only_jar_names_and_sizes(self):
        server = self.root / "server"
        plugins = server / "plugins"
        plugins.mkdir(parents=True)
        (plugins / "THERIAN-Core.jar").write_bytes(b"plugin-jar")
        (plugins / "readme.txt").write_text("not a plugin", encoding="utf-8")
        report = collect_report(server)
        inventory = report["plugin_inventory"]
        self.assertEqual(inventory["jar_count"], 1)
        self.assertEqual(inventory["jars"][0]["name"], "THERIAN-Core.jar")
        self.assertEqual(inventory["jars"][0]["size_bytes"], len(b"plugin-jar"))
        self.assertNotIn(str(server), json.dumps(report))
        self.assertNotIn("readme.txt", json.dumps(report))

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative inventory is required")
    def test_plugin_inventory_detects_plugins_created_after_missing_descriptor_lookup(self):
        server = self.root / "server"
        server.mkdir()
        plugins = server / "plugins"
        original_stat = os.stat
        created = False

        def create_plugins_after_missing_descriptor_lookup(path, *args, **kwargs):
            nonlocal created
            if path == "plugins" and kwargs.get("dir_fd") is not None and not created:
                created = True
                plugins.mkdir()
                (plugins / "THERIAN-Core.jar").write_bytes(b"plugin")
                raise FileNotFoundError("simulated missing result before directory creation")
            return original_stat(path, *args, **kwargs)

        with patch(
            "therian_diagnostics.os.stat",
            side_effect=create_plugins_after_missing_descriptor_lookup,
        ):
            with self.assertRaisesRegex(
                DiagnosticsError, "Каталог plugins появился во время инвентаризации"
            ):
                collect_report(server)

        self.assertTrue(created)
        self.assertTrue((plugins / "THERIAN-Core.jar").is_file())

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative inventory is required")
    def test_plugin_inventory_rejects_plugins_symlink_swapped_before_open(self):
        server = self.root / "server"
        plugins = server / "plugins"
        plugins.mkdir(parents=True)
        (plugins / "THERIAN-Core.jar").write_bytes(b"local-plugin")
        external = self.root / "external-plugins-before-open"
        external.mkdir()
        external_jar = external / "External.jar"
        external_jar.write_bytes(b"external-plugin")
        moved_plugins = server / "plugins-original"
        original_open = os.open
        replaced = False

        def replace_plugins_before_open(path, flags, *args, **kwargs):
            nonlocal replaced
            if path == "plugins" and kwargs.get("dir_fd") is not None and not replaced:
                replaced = True
                plugins.rename(moved_plugins)
                plugins.symlink_to(external, target_is_directory=True)
            return original_open(path, flags, *args, **kwargs)

        with patch("therian_diagnostics.os.open", side_effect=replace_plugins_before_open):
            with self.assertRaisesRegex(DiagnosticsError, "Не удалось безопасно открыть каталог plugins"):
                collect_report(server)

        self.assertTrue(replaced)
        self.assertTrue(external_jar.is_file())
        self.assertTrue((moved_plugins / "THERIAN-Core.jar").is_file())
        self.assertTrue(plugins.is_symlink())
        plugins.unlink()
        shutil.rmtree(moved_plugins)
        shutil.rmtree(external)

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative inventory is required")
    def test_plugin_inventory_rejects_jar_replaced_with_symlink_after_listing(self):
        server = self.root / "server"
        plugins = server / "plugins"
        plugins.mkdir(parents=True)
        jar = plugins / "THERIAN-Core.jar"
        jar.write_bytes(b"local-plugin")
        external_jar = self.root / "external-plugin-after-listing.jar"
        external_jar.write_bytes(b"external-plugin")
        displaced = self.root / "original-plugin-jar"
        original_stat = os.stat
        replaced = False

        def replace_jar_before_descriptor_stat(path, *args, **kwargs):
            nonlocal replaced
            if path == jar.name and kwargs.get("dir_fd") is not None and not replaced:
                replaced = True
                jar.rename(displaced)
                jar.symlink_to(external_jar)
            return original_stat(path, *args, **kwargs)

        with patch("therian_diagnostics.os.stat", side_effect=replace_jar_before_descriptor_stat):
            with self.assertRaisesRegex(DiagnosticsError, "Неподдерживаемая запись в каталоге plugins"):
                collect_report(server)

        self.assertTrue(replaced)
        self.assertTrue(jar.is_symlink())
        self.assertEqual(external_jar.read_bytes(), b"external-plugin")
        self.assertEqual(displaced.read_bytes(), b"local-plugin")
        jar.unlink()
        displaced.unlink()
        external_jar.unlink()

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative inventory is required")
    def test_plugin_inventory_detects_plugins_path_replaced_after_directory_open(self):
        server = self.root / "server"
        plugins = server / "plugins"
        plugins.mkdir(parents=True)
        (plugins / "THERIAN-Core.jar").write_bytes(b"local-plugin")
        external = self.root / "external-plugins-after-open"
        external.mkdir()
        (external / "External.jar").write_bytes(b"external-plugin")
        moved_plugins = server / "plugins-original-after-open"
        original_open = os.open
        original_scandir = os.scandir
        plugins_descriptors = set()
        replaced = False

        def record_plugins_descriptor(path, flags, *args, **kwargs):
            descriptor = original_open(path, flags, *args, **kwargs)
            if path == "plugins" and kwargs.get("dir_fd") is not None:
                plugins_descriptors.add(descriptor)
            return descriptor

        def replace_path_before_scandir(path):
            nonlocal replaced
            if isinstance(path, int) and path in plugins_descriptors and not replaced:
                replaced = True
                plugins.rename(moved_plugins)
                plugins.symlink_to(external, target_is_directory=True)
            return original_scandir(path)

        with patch("therian_diagnostics.os.open", side_effect=record_plugins_descriptor):
            with patch("therian_diagnostics.os.scandir", side_effect=replace_path_before_scandir):
                with self.assertRaisesRegex(
                    DiagnosticsError, "Каталог plugins был заменён во время инвентаризации"
                ):
                    collect_report(server)

        self.assertTrue(replaced)
        self.assertTrue(plugins.is_symlink())
        self.assertTrue((moved_plugins / "THERIAN-Core.jar").is_file())
        self.assertTrue((external / "External.jar").is_file())
        plugins.unlink()
        shutil.rmtree(moved_plugins)
        shutil.rmtree(external)

    @unittest.skipUnless(os.name == "nt", "Windows path-based diagnostics fallback")
    def test_detects_plugin_directory_created_after_initial_missing_check(self):
        server = self.root / "server"
        server.mkdir()
        plugins = server / "plugins"
        original_lstat = Path.lstat
        created = False

        def create_after_missing_lookup(path):
            nonlocal created
            if path == plugins and not created:
                created = True
                plugins.mkdir()
                (plugins / "THERIAN-Core.jar").write_bytes(b"plugin")
                raise FileNotFoundError("simulated missing result before directory creation")
            return original_lstat(path)

        with patch.object(Path, "lstat", autospec=True, side_effect=create_after_missing_lookup):
            with self.assertRaisesRegex(DiagnosticsError, "появился во время инвентаризации"):
                collect_report(server)

        self.assertTrue(created)
        self.assertTrue((plugins / "THERIAN-Core.jar").is_file())

    @unittest.skipUnless(os.name == "nt", "Windows path-based diagnostics fallback")
    def test_detects_transient_plugins_directory_created_and_removed_after_missing_lookup(self):
        server = self.root / "server"
        server.mkdir()
        plugins = server / "plugins"
        original_lstat = Path.lstat
        lookups = 0
        changed = False

        def create_and_remove_between_missing_lookups(path):
            nonlocal lookups, changed
            if path == plugins:
                lookups += 1
                if lookups == 1:
                    raise FileNotFoundError("simulated initial missing plugins directory")
                if lookups == 2:
                    changed = True
                    plugins.mkdir()
                    plugins.rmdir()
                    server_info = original_lstat(server)
                    os.utime(
                        server,
                        ns=(
                            server_info.st_atime_ns,
                            server_info.st_mtime_ns + 2_000_000_000,
                        ),
                    )
            return original_lstat(path)

        with patch.object(
            Path, "lstat", autospec=True, side_effect=create_and_remove_between_missing_lookups
        ):
            with self.assertRaisesRegex(
                DiagnosticsError, "Каталог сервера изменился во время проверки отсутствующего plugins"
            ):
                collect_report(server)

        self.assertTrue(changed)
        self.assertFalse(plugins.exists())

    @unittest.skipUnless(os.name == "nt", "Windows path-based diagnostics fallback")
    def test_detects_plugin_jar_modified_during_inventory(self):
        server = self.root / "server"
        plugins = server / "plugins"
        plugins.mkdir(parents=True)
        jar = plugins / "THERIAN-Core.jar"
        jar.write_bytes(b"initial")
        original_lstat = Path.lstat
        modified = False

        def modify_after_initial_snapshot(path):
            nonlocal modified
            if path == jar and not modified:
                info = original_lstat(path)
                jar.write_bytes(b"changed-plugin-size")
                modified = True
                return info
            return original_lstat(path)

        with patch.object(Path, "lstat", autospec=True, side_effect=modify_after_initial_snapshot):
            with self.assertRaisesRegex(DiagnosticsError, "JAR изменился во время инвентаризации"):
                collect_report(server)

        self.assertTrue(modified)
        self.assertEqual(jar.read_bytes(), b"changed-plugin-size")

    def test_rejects_plugin_directory_symlink(self):
        server = self.root / "server"
        server.mkdir()
        external = self.root / "external-plugins"
        external.mkdir()
        link = server / "plugins"
        try:
            link.symlink_to(external, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is not permitted in this environment")
        with self.assertRaises(DiagnosticsError):
            collect_report(server)

    @unittest.skipUnless(os.name == "nt", "Windows path-based diagnostics fallback")
    def test_detects_plugin_entry_added_after_directory_listing(self):
        server = self.root / "server"
        plugins = server / "plugins"
        plugins.mkdir(parents=True)
        (plugins / "THERIAN-Core.jar").write_bytes(b"plugin")
        late_jar = plugins / "Late-Plugin.jar"
        original_iterdir = Path.iterdir
        changed = False

        def add_jar_after_listing(path):
            nonlocal changed
            entries = list(original_iterdir(path))
            if path == plugins and not changed:
                changed = True
                late_jar.write_bytes(b"late-plugin")
                info = plugins.stat()
                os.utime(
                    plugins,
                    ns=(info.st_atime_ns, info.st_mtime_ns + 2_000_000_000),
                )
            return iter(entries)

        with patch.object(Path, "iterdir", autospec=True, side_effect=add_jar_after_listing):
            with self.assertRaisesRegex(
                DiagnosticsError, "Каталог plugins был заменён или изменён"
            ):
                collect_report(server)

        self.assertTrue(changed)
        self.assertTrue(late_jar.is_file())

    @unittest.skipUnless(os.name == "nt", "Windows path-based diagnostics fallback")
    def test_detects_server_entry_added_after_plugin_listing(self):
        server = self.root / "server"
        plugins = server / "plugins"
        plugins.mkdir(parents=True)
        (plugins / "THERIAN-Core.jar").write_bytes(b"plugin")
        late_entry = server / "late-server-entry.txt"
        original_iterdir = Path.iterdir
        changed = False

        def add_server_entry_after_listing(path):
            nonlocal changed
            entries = list(original_iterdir(path))
            if path == plugins and not changed:
                changed = True
                late_entry.write_text("concurrent change", encoding="utf-8")
                info = server.stat()
                os.utime(
                    server,
                    ns=(info.st_atime_ns, info.st_mtime_ns + 2_000_000_000),
                )
            return iter(entries)

        with patch.object(Path, "iterdir", autospec=True, side_effect=add_server_entry_after_listing):
            with self.assertRaisesRegex(
                DiagnosticsError, "Каталог сервера был заменён или изменён"
            ):
                collect_report(server)

        self.assertTrue(changed)
        self.assertTrue(late_entry.is_file())

    @unittest.skipUnless(os.name == "nt", "Windows path-based diagnostics fallback")
    def test_detects_plugin_directory_replacement_during_inventory(self):
        server = self.root / "server"
        plugins = server / "plugins"
        plugins.mkdir(parents=True)
        (plugins / "THERIAN-Core.jar").write_bytes(b"plugin")
        external = self.root / "external-plugins"
        external.mkdir()
        (external / "external.jar").write_bytes(b"external")
        original_iterdir = Path.iterdir
        replaced = False

        def replace_before_listing(path):
            nonlocal replaced
            if path == plugins and not replaced:
                replaced = True
                plugins.rename(server / "plugins-original")
                try:
                    plugins.symlink_to(external, target_is_directory=True)
                except (OSError, NotImplementedError) as exc:
                    self.skipTest(f"Directory symlink creation is unavailable: {exc}")
            return original_iterdir(path)

        with patch.object(Path, "iterdir", autospec=True, side_effect=replace_before_listing):
            with self.assertRaisesRegex(DiagnosticsError, "заменён во время инвентаризации"):
                collect_report(server)


    def test_rejects_plugin_jar_symlink(self):
        server = self.root / "server"
        plugins = server / "plugins"
        plugins.mkdir(parents=True)
        external_jar = self.root / "external.jar"
        external_jar.write_bytes(b"outside-plugin-data")
        link = plugins / "external.jar"
        try:
            link.symlink_to(external_jar)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is not permitted in this environment")
        with self.assertRaises(DiagnosticsError):
            collect_report(server)

    def test_plugin_inventory_uses_lstat_after_symlink_check_race(self):
        server = self.root / "server"
        plugins = server / "plugins"
        plugins.mkdir(parents=True)
        external_jar = self.root / "external.jar"
        external_jar.write_bytes(b"outside-plugin-data")
        link = plugins / "external.jar"
        try:
            link.symlink_to(external_jar)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is not permitted in this environment")

        original_is_symlink = Path.is_symlink
        original_is_file = Path.is_file
        with (
            patch.object(
                Path,
                "is_symlink",
                autospec=True,
                side_effect=lambda path: False if path == link else original_is_symlink(path),
            ),
            patch.object(
                Path,
                "is_file",
                autospec=True,
                side_effect=lambda path: True if path == link else original_is_file(path),
            ),
        ):
            with self.assertRaises(DiagnosticsError):
                collect_report(server)

    def test_report_writer_preserves_temp_when_file_identity_is_unavailable(self):
        output = self.root / "report.json"
        original_mkstemp = tempfile.mkstemp
        original_fstat = os.fstat
        created = {}

        def capture_temp_file(*args, **kwargs):
            fd, name = original_mkstemp(*args, **kwargs)
            created["fd"] = fd
            created["path"] = Path(name)
            return fd, name

        with patch(
            "therian_diagnostics.tempfile.mkstemp", side_effect=capture_temp_file
        ):
            with patch(
                "therian_diagnostics.os.fstat",
                return_value=SimpleNamespace(st_dev=7, st_ino=0),
            ):
                with self.assertRaisesRegex(
                    DiagnosticsError, "Не удалось определить владельца временного отчёта"
                ):
                    write_report({"safe": True}, output)

        self.assertFalse(output.exists())
        self.assertTrue(created["path"].is_file())
        with self.assertRaises(OSError):
            original_fstat(created["fd"])

    def test_report_writer_rejects_symlink_without_touching_target(self):
        target = self.root / "existing-report.json"
        target.write_text('{"keep": true}', encoding="utf-8")
        link = self.root / "report-link.json"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is not permitted in this environment")
        with self.assertRaises(DiagnosticsError):
            write_report({"keep": False}, link)
        self.assertEqual(target.read_text(encoding="utf-8"), '{"keep": true}')

    def test_report_writer_rejects_broken_symlink(self):
        link = self.root / "broken-report-link.json"
        try:
            link.symlink_to(self.root / "missing-report.json")
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is not permitted in this environment")
        with self.assertRaises(DiagnosticsError):
            write_report({"unexpected": True}, link)
        self.assertTrue(link.is_symlink())
        self.assertFalse((self.root / "missing-report.json").exists())

    def test_tcp_probe_reports_reachable_local_listener(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            port = listener.getsockname()[1]
            report = collect_report(probe_host="127.0.0.1", probe_port=port)
            self.assertEqual(report["tcp_probe"]["state"], "reachable")
            self.assertEqual(report["tcp_probe"]["port"], port)
            self.assertEqual(report["tcp_probe"]["host"], "127.0.0.1")

    def test_tcp_probe_reports_closed_local_port(self):
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        report = collect_report(probe_host="127.0.0.1", probe_port=port)
        self.assertEqual(report["tcp_probe"]["state"], "unreachable")

    @patch("therian_diagnostics.socket.create_connection", side_effect=socket.timeout)
    def test_tcp_probe_reports_timeout(self, _connect):
        report = collect_report(probe_host="127.0.0.1", probe_port=25565)
        self.assertEqual(report["tcp_probe"]["state"], "timeout")

    def test_tcp_probe_requires_host_and_port_together(self):
        with self.assertRaises(DiagnosticsError):
            collect_report(probe_host="127.0.0.1")
        with self.assertRaises(DiagnosticsError):
            collect_report(probe_port=25565)

    def test_tcp_probe_rejects_invalid_port(self):
        for port in (0, 65536):
            with self.subTest(port=port), self.assertRaises(DiagnosticsError):
                collect_report(probe_host="127.0.0.1", probe_port=port)

    def test_tcp_probe_rejects_hostnames_without_starting_dns_lookup(self):
        with self.assertRaisesRegex(DiagnosticsError, "буквальный IPv4- или IPv6-адрес"):
            collect_report(probe_host="localhost", probe_port=25565)

    def test_report_writer_closes_descriptor_when_identity_check_fails(self):
        output = self.root / "fstat-failure.json"
        opened_descriptors = []

        def fail_fstat(fd):
            opened_descriptors.append(fd)
            raise OSError("simulated fstat failure")

        with patch("therian_diagnostics.os.fstat", side_effect=fail_fstat):
            with self.assertRaisesRegex(
                DiagnosticsError, "Не удалось определить владельца временного отчёта"
            ) as raised:
                write_report({"safe": True}, output)

        self.assertIn("fstat-failure.json", str(raised.exception))
        self.assertFalse(output.exists())
        self.assertEqual(len(opened_descriptors), 1)
        with self.assertRaises(OSError):
            os.fstat(opened_descriptors[0])
        leftovers = list(self.root.glob(f".{output.name}.*.tmp"))
        self.assertEqual(len(leftovers), 1)
        self.assertTrue(leftovers[0].is_file())
        leftovers[0].unlink()

    def test_report_writer_closes_descriptor_when_fdopen_fails(self):
        output = self.root / "fdopen-failure.json"
        opened_descriptors = []

        def fail_fdopen(fd, *_args, **_kwargs):
            opened_descriptors.append(fd)
            raise OSError("simulated fdopen failure")

        with patch("therian_diagnostics.os.fdopen", side_effect=fail_fdopen):
            with self.assertRaisesRegex(OSError, "simulated fdopen failure"):
                write_report({"safe": True}, output)

        self.assertFalse(output.exists())
        self.assertEqual(len(opened_descriptors), 1)
        with self.assertRaises(OSError):
            os.fstat(opened_descriptors[0])

    def test_report_writer_cleans_partial_file_when_interrupted(self):
        output = self.root / "interrupted-report.json"

        with patch("therian_diagnostics.json.dump", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                write_report({"partial": True}, output)

        self.assertFalse(output.exists())

    def test_report_writer_cleans_temporary_file_when_fsync_fails(self):
        output = self.root / "fsync-failure-report.json"

        with patch("therian_diagnostics.os.fsync", side_effect=OSError("simulated fsync failure")):
            with self.assertRaisesRegex(OSError, "simulated fsync failure"):
                write_report({"complete": False}, output)

        self.assertFalse(output.exists())
        self.assertEqual(list(self.root.glob(f".{output.name}.*.tmp")), [])

    @unittest.skipUnless(os.name == "posix", "POSIX directory fsync is required")
    def test_report_writer_keeps_temp_link_when_parent_directory_fsync_fails(self):
        import stat

        output = self.root / "directory-fsync-failure-report.json"
        original_fsync = os.fsync

        def fail_only_directory_fsync(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError("simulated report parent directory fsync failure")
            return original_fsync(fd)

        with patch("therian_diagnostics.os.fsync", side_effect=fail_only_directory_fsync):
            with self.assertRaisesRegex(
                DiagnosticsError, "сохранение записи каталога не подтверждено"
            ) as raised:
                write_report({"durable": True}, output)

        self.assertIn("simulated report parent directory fsync failure", str(raised.exception))
        self.assertEqual(
            json.loads(output.read_text(encoding="utf-8")),
            {"durable": True},
        )
        temporary = next(self.root.glob(f".{output.name}.*.tmp"))
        self.assertEqual(temporary.stat().st_ino, output.stat().st_ino)
        output.unlink()
        temporary.unlink()

    @unittest.skipUnless(os.name == "posix", "POSIX directory descriptor behavior is required")
    def test_report_writer_closes_parent_directory_fd_when_fstat_fails(self):
        output = self.root / "parent-fstat-failure-report.json"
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
                raise OSError("simulated report parent directory fstat failure")
            return original_fstat(descriptor)

        with patch("therian_diagnostics.os.open", side_effect=capture_parent_descriptor):
            with patch("therian_diagnostics.os.fstat", side_effect=fail_parent_fstat):
                with self.assertRaisesRegex(
                    DiagnosticsError, "сохранение записи каталога не подтверждено"
                ):
                    write_report({"durable": True}, output)

        self.assertEqual(len(parent_descriptors), 1)
        for descriptor in parent_descriptors:
            with self.assertRaises(OSError):
                original_fstat(descriptor)

        self.assertEqual(json.loads(output.read_text(encoding="utf-8")), {"durable": True})
        temporary = next(self.root.glob(f".{output.name}.*.tmp"))
        self.assertEqual(temporary.stat().st_ino, output.stat().st_ino)
        output.unlink()
        temporary.unlink()

    @unittest.skipUnless(os.name == "posix", "POSIX directory descriptor behavior is required")
    def test_report_parent_fsync_does_not_retry_close_after_close_error(self):
        import therian_diagnostics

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

        with patch("therian_diagnostics.os.open", side_effect=capture_parent_descriptor):
            with patch("therian_diagnostics.os.close", side_effect=close_then_report_error):
                with patch("therian_diagnostics.os.fsync"):
                    with self.assertRaisesRegex(
                        DiagnosticsError, "Не удалось синхронизировать каталог диагностического отчёта"
                    ):
                        therian_diagnostics._fsync_report_parent_directory(
                            Path("/"), (root_info.st_dev, root_info.st_ino)
                        )

        self.assertEqual(len(parent_descriptors), 1)
        self.assertEqual(close_attempts, {next(iter(parent_descriptors)): 1})

    @unittest.skipUnless(os.name == "posix", "Descriptor-relative publication requires POSIX")
    def test_report_publication_stays_in_open_parent_when_path_is_replaced(self):
        output = self.root / "reports" / "report.json"
        original_link = os.link
        displaced_parent = self.root / "displaced-report-parent"
        replacement_parent = output.parent

        def replace_parent_before_link(source, destination, **kwargs):
            self.assertIn("src_dir_fd", kwargs)
            self.assertIn("dst_dir_fd", kwargs)
            replacement_parent.rename(displaced_parent)
            replacement_parent.mkdir()
            return original_link(source, destination, **kwargs)

        with patch("therian_diagnostics.os.link", side_effect=replace_parent_before_link):
            with self.assertRaisesRegex(
                DiagnosticsError, "сохранение записи каталога не подтверждено"
            ):
                write_report({"safe": True}, output)

        published_in_original = displaced_parent / output.name
        self.assertEqual(
            json.loads(published_in_original.read_text(encoding="utf-8")),
            {"safe": True},
        )
        self.assertFalse(output.exists())
        temporary = next(displaced_parent.glob(f".{output.name}.*.tmp"))
        self.assertEqual(
            temporary.stat().st_ino,
            published_in_original.stat().st_ino,
        )
        published_in_original.unlink()
        temporary.unlink()
        shutil.rmtree(displaced_parent)
        shutil.rmtree(replacement_parent)

    def test_report_writer_reports_published_file_if_interrupted_after_link(self):
        output = self.root / "published-before-interrupt.json"
        original_link = os.link

        def link_then_interrupt(source, destination, **kwargs):
            original_link(source, destination, **kwargs)
            raise KeyboardInterrupt("simulated interruption after report publication")

        with patch("therian_diagnostics.os.link", side_effect=link_then_interrupt):
            with self.assertRaisesRegex(
                DiagnosticsError, "Диагностический отчёт опубликован"
            ) as raised:
                write_report({"complete": True}, output)

        self.assertIn("simulated interruption after report publication", str(raised.exception))
        self.assertEqual(
            json.loads(output.read_text(encoding="utf-8")),
            {"complete": True},
        )
        self.assertEqual(list(self.root.glob(f".{output.name}.*.tmp")), [])

    def test_report_is_not_visible_until_complete_json_is_written(self):
        output = self.root / "atomic-report.json"
        original_dump = json.dump
        observed_visibility = []

        def inspect_then_dump(report, stream, **kwargs):
            observed_visibility.append(output.exists())
            original_dump(report, stream, **kwargs)

        with patch("therian_diagnostics.json.dump", side_effect=inspect_then_dump):
            write_report({"complete": True}, output)

        self.assertEqual(observed_visibility, [False])
        self.assertEqual(json.loads(output.read_text(encoding="utf-8")), {"complete": True})
        self.assertEqual(list(self.root.glob(f".{output.name}.*.tmp")), [])

    def test_report_publication_does_not_replace_destination_created_during_write(self):
        output = self.root / "report-race.json"
        original_link = os.link

        def create_destination_then_link(source, destination, **kwargs):
            output.write_text('{"external": true}', encoding="utf-8")
            original_link(source, destination, **kwargs)

        with patch("therian_diagnostics.os.link", side_effect=create_destination_then_link):
            with self.assertRaisesRegex(DiagnosticsError, "уже существует"):
                write_report({"internal": True}, output)

        self.assertEqual(json.loads(output.read_text(encoding="utf-8")), {"external": True})
        self.assertEqual(list(self.root.glob(f".{output.name}.*.tmp")), [])

    def test_report_writer_rejects_temp_path_replaced_immediately_before_link(self):
        output = self.root / "report-temp-path-replaced.json"
        original_link = os.link
        displaced = self.root / "verified-report-temp-displaced.json"

        def replace_temp_then_link(source, destination, **kwargs):
            source_path = output.parent / source
            source_path.rename(displaced)
            source_path.write_text('{"foreign": true}', encoding="utf-8")
            original_link(source, destination, **kwargs)

        with patch("therian_diagnostics.os.link", side_effect=replace_temp_then_link):
            with self.assertRaisesRegex(
                DiagnosticsError, "не ссылается на проверенный временный JSON"
            ) as raised:
                write_report({"trusted": True}, output)

        self.assertIn("Не используйте его", str(raised.exception))
        self.assertEqual(output.read_text(encoding="utf-8"), '{"foreign": true}')
        self.assertEqual(displaced.read_text(encoding="utf-8"), '{\n  "trusted": true\n}\n')
        temporary = next(self.root.glob(f".{output.name}.*.tmp"))
        self.assertEqual(temporary.read_text(encoding="utf-8"), '{"foreign": true}')
        output.unlink()
        temporary.unlink()
        displaced.unlink()

    def test_report_file_is_exclusive(self):
        output = self.root / "report.json"
        write_report({"safe": True}, output)
        with self.assertRaises(DiagnosticsError):
            write_report({"safe": False}, output)
        self.assertTrue(json.loads(output.read_text(encoding="utf-8"))["safe"])

    def test_report_writer_does_not_delete_replacement_after_write_failure(self):
        if sys.platform == "win32":
            self.skipTest("Open-file replacement semantics differ on Windows")
        output = self.root / "report-replaced-during-write.json"
        displaced = self.root / "displaced-report-temp.json"

        def replace_then_fail(_report, _stream, **_kwargs):
            temporary = next(self.root.glob(f".{output.name}.*.tmp"))
            temporary.rename(displaced)
            temporary.write_text('{"replacement": true}', encoding="utf-8")
            raise OSError("simulated write failure")

        with patch("therian_diagnostics.json.dump", side_effect=replace_then_fail):
            with self.assertRaisesRegex(DiagnosticsError, "не удалось безопасно удалить"):
                write_report({"original": True}, output)

        temporary = next(self.root.glob(f".{output.name}.*.tmp"))
        self.assertEqual(temporary.read_text(encoding="utf-8"), '{"replacement": true}')
        self.assertTrue(displaced.is_file())
        self.assertFalse(output.exists())
        temporary.unlink()
        displaced.unlink()

    def test_rejects_reparse_point_in_server_parent_path(self):
        import therian_diagnostics

        parent = self.root / "junction-like-server-parent"
        parent.mkdir()
        server = parent / "server"
        server.mkdir()
        info = parent.lstat()
        original_check = therian_diagnostics._is_link_or_reparse_point

        def mark_parent_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with patch("therian_diagnostics._is_link_or_reparse_point", side_effect=mark_parent_as_reparse):
            with self.assertRaisesRegex(DiagnosticsError, "Путь каталога сервера"):
                collect_report(server)

    def test_report_writer_rejects_reparse_point_in_parent_path(self):
        import therian_diagnostics

        parent = self.root / "junction-like-report-parent"
        parent.mkdir()
        output = parent / "report.json"
        info = parent.lstat()
        original_check = therian_diagnostics._is_link_or_reparse_point

        def mark_parent_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with patch("therian_diagnostics._is_link_or_reparse_point", side_effect=mark_parent_as_reparse):
            with self.assertRaisesRegex(DiagnosticsError, "Путь диагностического отчёта"):
                write_report({"not": "written"}, output)

        self.assertFalse(output.exists())

    def test_rejects_server_directory_reparse_point(self):
        import therian_diagnostics

        server = self.root / "server"
        server.mkdir()
        info = server.lstat()
        original_check = therian_diagnostics._is_link_or_reparse_point

        def mark_server_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with patch("therian_diagnostics._is_link_or_reparse_point", side_effect=mark_server_as_reparse):
            with self.assertRaisesRegex(DiagnosticsError, "reparse point"):
                collect_report(server)

    def test_rejects_plugins_directory_reparse_point(self):
        import therian_diagnostics

        server = self.root / "server"
        plugins = server / "plugins"
        plugins.mkdir(parents=True)
        info = plugins.lstat()
        original_check = therian_diagnostics._is_link_or_reparse_point

        def mark_plugins_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with (
            patch("therian_diagnostics._java_version", return_value={"available": False, "version_lines": []}),
            patch("therian_diagnostics._is_link_or_reparse_point", side_effect=mark_plugins_as_reparse),
        ):
            with self.assertRaisesRegex(DiagnosticsError, "reparse point"):
                collect_report(server)

    def test_rejects_plugin_jar_reparse_point(self):
        import therian_diagnostics

        server = self.root / "server"
        plugins = server / "plugins"
        plugins.mkdir(parents=True)
        jar = plugins / "THERIAN-Core.jar"
        jar.write_bytes(b"plugin")
        info = jar.lstat()
        original_check = therian_diagnostics._is_link_or_reparse_point

        def mark_jar_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with (
            patch("therian_diagnostics._java_version", return_value={"available": False, "version_lines": []}),
            patch("therian_diagnostics._is_link_or_reparse_point", side_effect=mark_jar_as_reparse),
        ):
            with self.assertRaisesRegex(DiagnosticsError, "Неподдерживаемая запись"):
                collect_report(server)

    def test_report_writer_rejects_reparse_point(self):
        import therian_diagnostics

        output = self.root / "reparse-report.json"
        output.write_text("keep unchanged", encoding="utf-8")
        info = output.lstat()
        original_check = therian_diagnostics._is_link_or_reparse_point

        def mark_output_as_reparse(candidate_info):
            if (candidate_info.st_dev, candidate_info.st_ino) == (info.st_dev, info.st_ino):
                return True
            return original_check(candidate_info)

        with patch("therian_diagnostics._is_link_or_reparse_point", side_effect=mark_output_as_reparse):
            with self.assertRaisesRegex(DiagnosticsError, "reparse point"):
                write_report({"changed": True}, output)

        self.assertEqual(output.read_text(encoding="utf-8"), "keep unchanged")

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
