import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.worldgen.coordinate_contract import load_bundle_coordinate_manifest
from tools.worldgen.export_terrain_bundle import CELL, FORMAT_VERSION, HEADER, MAGIC


class TerrainBundleCoordinateContractTests(unittest.TestCase):
    def create_bundle(self, directory: Path):
        bundle = directory / "terrain.bundle"
        layers = directory / "layers.npz"
        layers.write_bytes(b"canonical-layer-fixture")
        width, height = 16, 16
        origin_x, origin_z = 1200, -400
        header = HEADER.pack(
            MAGIC, width, height, 63, -64, 320,
            origin_x, origin_z, 8, 8,
        )
        bundle.write_bytes(header + bytes(width * height * CELL.itemsize))
        bundle_sha = hashlib.sha256(bundle.read_bytes()).hexdigest()
        layers_sha = hashlib.sha256(layers.read_bytes()).hexdigest()
        manifest = {
            "format": "THERIAN terrain bundle",
            "format_version": FORMAT_VERSION,
            "sha256": bundle_sha,
            "source_bundle_sha256": bundle_sha,
            "source_layers_sha256": layers_sha,
            "coordinate_contract_version": 1,
            "raster_coordinate_system": "LOCAL_XZ",
            "world_coordinate_system": "MINECRAFT_BLOCK_XZ",
            "coordinate_system": "LOCAL_XZ",
            "cell_addressing": "integer_block_columns",
            "origin_x": origin_x,
            "origin_z": origin_z,
            "origin_status": "local_generation_origin_only",
            "resolution": [width, height],
            "world_origin": [origin_x, origin_z],
            "world_origin_status": "local_generation_origin_not_global_lore_coordinates",
        }
        Path(str(bundle) + ".json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
        return bundle, layers, manifest

    def test_loads_matching_manifest_header_and_source_layers(self):
        with tempfile.TemporaryDirectory() as temp:
            bundle, layers, _ = self.create_bundle(Path(temp))
            contract = load_bundle_coordinate_manifest(bundle, layers)

        self.assertEqual(contract["coordinate_contract_version"], 1)
        self.assertEqual(contract["coordinate_system"], "MINECRAFT_BLOCK_XZ")
        self.assertEqual(contract["origin_x"], 1200)
        self.assertEqual(contract["origin_z"], -400)
        self.assertEqual(contract["width"], 16)
        self.assertEqual(contract["height"], 16)

    def test_rejects_manifest_origin_that_differs_from_binary_header(self):
        with tempfile.TemporaryDirectory() as temp:
            bundle, layers, manifest = self.create_bundle(Path(temp))
            manifest["origin_x"] = 0
            Path(str(bundle) + ".json").write_text(
                json.dumps(manifest), encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "world_origin"):
                load_bundle_coordinate_manifest(bundle, layers)

    def test_rejects_source_layer_fingerprint_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            bundle, layers, manifest = self.create_bundle(Path(temp))
            layers.write_bytes(b"different natural-layer source")
            with self.assertRaisesRegex(ValueError, "source fingerprint"):
                load_bundle_coordinate_manifest(bundle, layers)

    def test_rejects_bundle_tampering_after_manifest_creation(self):
        with tempfile.TemporaryDirectory() as temp:
            bundle, layers, _ = self.create_bundle(Path(temp))
            with bundle.open("ab") as stream:
                stream.write(b"tampered")
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                load_bundle_coordinate_manifest(bundle, layers)

    def test_rejects_missing_coordinate_contract_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            bundle, layers, manifest = self.create_bundle(Path(temp))
            del manifest["coordinate_contract_version"]
            Path(str(bundle) + ".json").write_text(
                json.dumps(manifest), encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "coordinate_contract_version"):
                load_bundle_coordinate_manifest(bundle, layers)

    def test_rejects_symbolic_link_to_bundle(self):
        with tempfile.TemporaryDirectory() as temp:
            bundle, layers, _ = self.create_bundle(Path(temp))
            link = Path(temp) / "linked.bundle"
            try:
                link.symlink_to(bundle)
            except (OSError, NotImplementedError):
                self.skipTest("symbolic links are unavailable in this environment")
            with self.assertRaisesRegex(ValueError, "regular file"):
                load_bundle_coordinate_manifest(link, layers)


if __name__ == "__main__":
    unittest.main()
