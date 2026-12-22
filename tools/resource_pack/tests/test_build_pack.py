import hashlib
import json
import os
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path

from tools.resource_pack.build_pack import build_pack, collect_pack_files


class BuildPackTests(unittest.TestCase):
    def create_pack(self, root: Path) -> Path:
        pack_root = root / "resource-pack"
        (pack_root / "assets" / "therian" / "textures" / "icons").mkdir(parents=True)
        (pack_root / "pack.mcmeta").write_text(
            json.dumps({
                "pack": {
                    "description": "Test pack",
                    "min_format": [75, 0],
                    "max_format": [75, 0],
                }
            }),
            encoding="utf-8",
        )
        (pack_root / "assets" / "therian" / "textures" / "icons" / "test.png").write_bytes(
            b"test-image-payload"
        )
        return pack_root

    def test_builds_zip_with_pack_metadata_and_assets_at_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pack_root = self.create_pack(root)
            output = root / "build" / "therian.zip"

            built_path, digest, asset_count = build_pack(pack_root, output)

            self.assertEqual(output, built_path)
            self.assertEqual(1, asset_count)
            self.assertEqual(hashlib.sha1(output.read_bytes()).hexdigest(), digest)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(
                    ["assets/therian/textures/icons/test.png", "pack.mcmeta"],
                    sorted(archive.namelist()),
                )
            checksum = output.with_suffix(output.suffix + ".sha1").read_text(encoding="ascii")
            self.assertEqual(f"{digest}  {output.name}\n", checksum)

    def test_build_is_reproducible(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pack_root = self.create_pack(root)
            output = root / "build" / "therian.zip"

            _, first_digest, _ = build_pack(pack_root, output)
            first_bytes = output.read_bytes()
            _, second_digest, _ = build_pack(pack_root, output)

            self.assertEqual(first_digest, second_digest)
            self.assertEqual(first_bytes, output.read_bytes())

    def test_refuses_metadata_only_pack(self):
        with tempfile.TemporaryDirectory() as temporary:
            pack_root = Path(temporary) / "resource-pack"
            (pack_root / "assets" / "therian").mkdir(parents=True)
            (pack_root / "pack.mcmeta").write_text(
                json.dumps({
                    "pack": {
                        "description": "Empty",
                        "min_format": [75, 0],
                        "max_format": [75, 0],
                    }
                }),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "metadata-only"):
                collect_pack_files(pack_root)

    def test_rejects_invalid_json_asset(self):
        with tempfile.TemporaryDirectory() as temporary:
            pack_root = self.create_pack(Path(temporary))
            invalid_json = pack_root / "assets" / "therian" / "items" / "broken.json"
            invalid_json.parent.mkdir(parents=True)
            invalid_json.write_text("{broken", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "Invalid JSON resource"):
                collect_pack_files(pack_root)

    def test_rejects_output_inside_asset_tree(self):
        with tempfile.TemporaryDirectory() as temporary:
            pack_root = self.create_pack(Path(temporary))
            output = pack_root / "assets" / "therian" / "generated.zip"

            with self.assertRaisesRegex(ValueError, "resource-pack/build"):
                build_pack(pack_root, output)

    def test_rejects_symlinked_assets_namespace(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pack_root = root / "resource-pack"
            assets_root = pack_root / "assets"
            assets_root.mkdir(parents=True)
            external_namespace = root / "external-therian"
            external_namespace.mkdir()
            (external_namespace / "outside.txt").write_text("outside", encoding="utf-8")
            (assets_root / "therian").symlink_to(external_namespace, target_is_directory=True)
            (pack_root / "pack.mcmeta").write_text(
                json.dumps({
                    "pack": {
                        "description": "Symlink test",
                        "min_format": [75, 0],
                        "max_format": [75, 0],
                    }
                }),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "Symbolic links"):
                collect_pack_files(pack_root)

    def test_rejects_symlinked_assets_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pack_root = root / "resource-pack"
            external_assets = root / "external-assets"
            (external_assets / "therian").mkdir(parents=True)
            (external_assets / "therian" / "outside.txt").write_text("outside", encoding="utf-8")
            (pack_root).mkdir()
            (pack_root / "assets").symlink_to(external_assets, target_is_directory=True)
            (pack_root / "pack.mcmeta").write_text(
                json.dumps({
                    "pack": {
                        "description": "Symlink test",
                        "min_format": [75, 0],
                        "max_format": [75, 0],
                    }
                }),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "Symbolic links"):
                collect_pack_files(pack_root)


    def test_rejects_symlink_output_without_touching_target(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pack_root = self.create_pack(root)
            target = root / "protected.bin"
            target.write_bytes(b"do not overwrite")
            output = root / "build" / "therian.zip"
            output.parent.mkdir()
            output.symlink_to(target)

            with self.assertRaisesRegex(ValueError, "Output path"):
                build_pack(pack_root, output)

            self.assertEqual(b"do not overwrite", target.read_bytes())
            self.assertTrue(output.is_symlink())

    def test_does_not_follow_predictable_archive_temp_symlink(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pack_root = self.create_pack(root)
            target = root / "protected.bin"
            target.write_bytes(b"do not overwrite")
            output = root / "build" / "therian.zip"
            output.parent.mkdir()
            temporary_link = output.with_name(output.name + ".tmp")
            temporary_link.symlink_to(target)

            build_pack(pack_root, output)

            self.assertEqual(b"do not overwrite", target.read_bytes())
            self.assertTrue(temporary_link.is_symlink())
            self.assertTrue(output.is_file())

    def test_does_not_follow_predictable_checksum_temp_symlink(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pack_root = self.create_pack(root)
            target = root / "protected.bin"
            target.write_bytes(b"do not overwrite")
            output = root / "build" / "therian.zip"
            output.parent.mkdir()
            checksum_temp = output.with_suffix(output.suffix + ".sha1").with_name(
                output.name + ".sha1.tmp"
            )
            checksum_temp.symlink_to(target)

            build_pack(pack_root, output)

            self.assertEqual(b"do not overwrite", target.read_bytes())
            self.assertTrue(checksum_temp.is_symlink())
            self.assertTrue(output.with_suffix(output.suffix + ".sha1").is_file())

    def test_rejects_symlinked_build_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pack_root = self.create_pack(root)
            external_build = root / "external-build"
            external_build.mkdir()
            (pack_root / "build").symlink_to(external_build, target_is_directory=True)

            with self.assertRaisesRegex(ValueError, "build must not be a symbolic link"):
                build_pack(pack_root, pack_root / "build" / "therian.zip")

    def test_rejects_symlinked_resource_pack_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            real_pack = self.create_pack(root)
            pack_link = root / "resource-pack-link"
            pack_link.symlink_to(real_pack, target_is_directory=True)

            with self.assertRaisesRegex(ValueError, "Resource-pack root"):
                collect_pack_files(pack_link)


    def test_rejects_non_integer_pack_format_components(self):
        with tempfile.TemporaryDirectory() as temporary:
            pack_root = self.create_pack(Path(temporary))
            metadata_path = pack_root / "pack.mcmeta"
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            metadata["pack"]["min_format"] = [75.0, 0]
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "pack format"):
                collect_pack_files(pack_root)

    def test_rejects_duplicate_keys_in_json_assets(self):
        with tempfile.TemporaryDirectory() as temporary:
            pack_root = self.create_pack(Path(temporary))
            invalid_json = pack_root / "assets" / "therian" / "items" / "duplicate.json"
            invalid_json.parent.mkdir(parents=True)
            invalid_json.write_text('{"model":"first","model":"second"}', encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
                collect_pack_files(pack_root)


    def test_pack_and_checksum_are_readable_by_web_server_user(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pack_root = self.create_pack(root)
            output = root / "build" / "therian.zip"

            build_pack(pack_root, output)

            if os.name != "nt":
                self.assertEqual(0o644, stat.S_IMODE(output.stat().st_mode))
                checksum = output.with_suffix(output.suffix + ".sha1")
                self.assertEqual(0o644, stat.S_IMODE(checksum.stat().st_mode))


if __name__ == "__main__":
    unittest.main()
