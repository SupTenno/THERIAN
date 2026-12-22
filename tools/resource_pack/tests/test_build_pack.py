import hashlib
import json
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


if __name__ == "__main__":
    unittest.main()
