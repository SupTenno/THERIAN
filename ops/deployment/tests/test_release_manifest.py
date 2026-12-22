from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "deployment"))

import validate_release_manifest
from validate_release_manifest import ManifestError, load_manifest, validate_manifest


class ReleaseManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.artifacts = self.root / "dist"
        self.artifacts.mkdir()
        payload = b"paper test artifact"
        (self.artifacts / "paper.jar").write_bytes(payload)
        self.manifest = {
            "schema_version": 1,
            "release_id": "2026-12-22_001",
            "created_utc": "2026-12-22T12:00:00Z",
            "source": {"repository": "SupTenno/THERIAN", "commit": "1" * 40},
            "runtime": {
                "minecraft": "1.21.11",
                "paper_build": "paper-1.21.11-45",
                "java": "21",
            },
            "artifacts": [{
                "name": "paper.jar",
                "version": "45",
                "sha256": hashlib.sha256(payload).hexdigest(),
            }],
            "plugins": [],
            "resource_pack": None,
            "config_changes": [],
            "data_migrations": [],
            "rollback": {
                "previous_release_id": "2026-12-21_001",
                "requires_data_restore": False,
                "notes": "Code rollback is compatible.",
            },
        }

    def test_valid_manifest_and_artifact(self) -> None:
        self.assertEqual(validate_manifest(self.manifest, self.artifacts), ["paper.jar"])

    def test_structure_only_does_not_require_files(self) -> None:
        self.assertEqual(validate_manifest(self.manifest), [])

    def test_rejects_modified_artifact(self) -> None:
        (self.artifacts / "paper.jar").write_bytes(b"modified")
        with self.assertRaisesRegex(ManifestError, "SHA-256 mismatch"):
            validate_manifest(self.manifest, self.artifacts)

    def test_rejects_artifact_replaced_while_hashing(self) -> None:
        artifact = self.artifacts / "paper.jar"
        original_sha256 = hashlib.sha256
        replaced = False

        class ReplacingDigest:
            def __init__(self) -> None:
                self.inner = original_sha256()

            def update(self, chunk: bytes) -> None:
                nonlocal replaced
                self.inner.update(chunk)
                if not replaced:
                    replacement = artifact.parent / "replacement.tmp"
                    replacement.write_bytes(b"replacement artifact")
                    replacement.replace(artifact)
                    replaced = True

            def hexdigest(self) -> str:
                return self.inner.hexdigest()

        with patch.object(validate_release_manifest.hashlib, "sha256", side_effect=ReplacingDigest):
            with self.assertRaisesRegex(ManifestError, "artifact changed while hashing"):
                validate_manifest(self.manifest, self.artifacts)

        self.assertTrue(replaced)
        self.assertEqual(artifact.read_bytes(), b"replacement artifact")

    def test_rejects_missing_artifact(self) -> None:
        (self.artifacts / "paper.jar").unlink()
        with self.assertRaisesRegex(ManifestError, "missing"):
            validate_manifest(self.manifest, self.artifacts)

    def test_rejects_path_traversal(self) -> None:
        broken = copy.deepcopy(self.manifest)
        broken["artifacts"][0]["name"] = "../paper.jar"
        with self.assertRaisesRegex(ManifestError, "unsafe"):
            validate_manifest(broken)

    def test_rejects_absolute_and_windows_paths(self) -> None:
        for name in ("/tmp/paper.jar", r"..\paper.jar", "C:/paper.jar"):
            broken = copy.deepcopy(self.manifest)
            broken["artifacts"][0]["name"] = name
            with self.subTest(name=name), self.assertRaises(ManifestError):
                validate_manifest(broken)

    def test_rejects_dot_and_empty_path_components_before_normalization(self) -> None:
        for name in ("artifacts/./paper.jar", "artifacts//paper.jar"):
            broken = copy.deepcopy(self.manifest)
            broken["artifacts"][0]["name"] = name
            with self.subTest(name=name), self.assertRaisesRegex(
                ManifestError, "unsafe path component"
            ):
                validate_manifest(broken)

    def test_rejects_symlinked_artifact(self) -> None:
        outside = self.root / "outside.jar"
        outside.write_bytes(b"paper test artifact")
        link = self.artifacts / "linked.jar"
        try:
            link.symlink_to(outside)
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"symlinks are unavailable: {exc}")
        broken = copy.deepcopy(self.manifest)
        broken["artifacts"][0]["name"] = "linked.jar"
        with self.assertRaisesRegex(ManifestError, "symbolic link"):
            validate_manifest(broken, self.artifacts)

    def test_rejects_symlinked_artifact_root(self) -> None:
        linked_root = self.root / "linked-dist"
        try:
            linked_root.symlink_to(self.artifacts, target_is_directory=True)
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"directory symlinks are unavailable: {exc}")
        with self.assertRaisesRegex(ManifestError, "non-symlink"):
            validate_manifest(self.manifest, linked_root)

    def test_rejects_placeholder_values(self) -> None:
        broken = copy.deepcopy(self.manifest)
        broken["runtime"]["paper_build"] = "REPLACE_WITH_BUILD"
        with self.assertRaisesRegex(ManifestError, "placeholder"):
            validate_manifest(broken)

    def test_commit_sha_length_matches_supported_git_object_formats(self) -> None:
        for length in (40, 64):
            broken = copy.deepcopy(self.manifest)
            broken["source"]["commit"] = "a" * length
            with self.subTest(length=length):
                self.assertEqual(validate_manifest(broken), [])

        for length in (39, 41, 63, 65):
            broken = copy.deepcopy(self.manifest)
            broken["source"]["commit"] = "a" * length
            with self.subTest(length=length), self.assertRaisesRegex(ManifestError, "source.commit"):
                validate_manifest(broken)

    def test_rejects_zero_commit_and_zero_digest(self) -> None:
        broken = copy.deepcopy(self.manifest)
        broken["source"]["commit"] = "0" * 40
        with self.assertRaisesRegex(ManifestError, "commit"):
            validate_manifest(broken)
        broken = copy.deepcopy(self.manifest)
        broken["artifacts"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ManifestError, "zero placeholder"):
            validate_manifest(broken)

    def test_rejects_wrong_runtime_and_boolean_schema_version(self) -> None:
        broken = copy.deepcopy(self.manifest)
        broken["runtime"]["minecraft"] = "1.21.10"
        with self.assertRaisesRegex(ManifestError, "1.21.11"):
            validate_manifest(broken)
        broken = copy.deepcopy(self.manifest)
        broken["schema_version"] = True
        with self.assertRaisesRegex(ManifestError, "integer 1"):
            validate_manifest(broken)

    def test_rejects_duplicate_artifact_names_case_insensitively(self) -> None:
        broken = copy.deepcopy(self.manifest)
        duplicate = copy.deepcopy(broken["artifacts"][0])
        duplicate["name"] = "PAPER.JAR"
        broken["plugins"] = [duplicate]
        with self.assertRaisesRegex(ManifestError, "duplicate artifact"):
            validate_manifest(broken)

    def test_rejects_windows_invalid_and_reserved_path_components(self) -> None:
        invalid_names = (
            "folder/a<b.jar",
            "folder/a>b.jar",
            'folder/a"b.jar',
            "folder/a|b.jar",
            "folder/a?b.jar",
            "folder/a*b.jar",
            "folder/bad\\x1f.jar",
            "folder /paper.jar",
            "folder./paper.jar",
            "CON",
            "con.txt",
            "CON .txt",
            "PRN.log",
            "AUX.dat",
            "NUL.jar",
            "CONIN$",
            "CONOUT$",
            "COM1",
            "LPT9.zip",
            "COM¹.bin",
            "LPT³.txt",
        )
        for name in invalid_names:
            broken = copy.deepcopy(self.manifest)
            broken["artifacts"][0]["name"] = name
            with self.subTest(name=name), self.assertRaisesRegex(
                ManifestError, "Windows-compatible"
            ):
                validate_manifest(broken)

    def test_allows_non_reserved_device_name_lookalikes(self) -> None:
        for name in ("COM10.jar", "LPT0.zip", "ordinary.name.jar", "folder/my-pack_v2.jar"):
            broken = copy.deepcopy(self.manifest)
            broken["artifacts"][0]["name"] = name
            with self.subTest(name=name):
                self.assertEqual(validate_manifest(broken), [])

    def test_rejects_unicode_normalization_duplicate_artifact_paths(self) -> None:
        broken = copy.deepcopy(self.manifest)
        duplicate = copy.deepcopy(broken["artifacts"][0])
        duplicate["name"] = "cafe\\u0301.jar"
        broken["artifacts"][0]["name"] = "café.jar"
        broken["plugins"] = [duplicate]
        with self.assertRaisesRegex(ManifestError, "duplicate artifact"):
            validate_manifest(broken)

    def test_rejects_case_collisions_in_artifact_directory_components(self) -> None:
        broken = copy.deepcopy(self.manifest)
        broken["artifacts"][0]["name"] = "Plugins/a.jar"
        second = copy.deepcopy(broken["artifacts"][0])
        second["name"] = "plugins/b.jar"
        broken["plugins"] = [second]
        with self.assertRaisesRegex(ManifestError, "component collides"):
            validate_manifest(broken)

    def test_rejects_artifact_file_directory_prefix_conflicts(self) -> None:
        conflicting_names = (
            ("settings", "settings/config.yml"),
            ("settings/config.yml", "settings"),
            ("Plugins", "plugins/child.jar"),
            ("plugins/child.jar", "Plugins"),
        )
        for first, second in conflicting_names:
            broken = copy.deepcopy(self.manifest)
            broken["artifacts"][0]["name"] = first
            other = copy.deepcopy(broken["artifacts"][0])
            other["name"] = second
            broken["plugins"] = [other]
            with self.subTest(first=first, second=second), self.assertRaisesRegex(
                ManifestError, "both a file and a directory|collides by case"
            ):
                validate_manifest(broken)

    def test_rejects_duplicate_json_keys(self) -> None:
        path = self.root / "duplicate.json"
        path.write_text('{"schema_version": 1, "schema_version": 1}', encoding="utf-8")
        with self.assertRaisesRegex(ManifestError, "duplicate JSON key"):
            load_manifest(path)

    def test_schema_and_validator_require_canonical_utc_z_suffix(self) -> None:
        schema_path = Path(__file__).resolve().parents[1] / "release-manifest.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(
            schema["properties"]["created_utc"]["pattern"],
            "Z$",
        )
        for timestamp in (
            "2026-12-22T12:00:00+00:00",
            "2026-12-22T12:00:00+03:00",
        ):
            broken = copy.deepcopy(self.manifest)
            broken["created_utc"] = timestamp
            with self.subTest(timestamp=timestamp), self.assertRaisesRegex(
                ManifestError, "UTC Z suffix"
            ):
                validate_manifest(broken)

    def test_rejects_non_utc_timestamp(self) -> None:
        broken = copy.deepcopy(self.manifest)
        broken["created_utc"] = "2026-12-22T12:00:00+03:00"
        with self.assertRaisesRegex(ManifestError, "UTC"):
            validate_manifest(broken)


if __name__ == "__main__":
    unittest.main()
