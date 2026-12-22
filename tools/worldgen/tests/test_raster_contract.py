import unittest
import tempfile
from pathlib import Path

from tools.worldgen.raster_contract import (
    canonical_metadata,
    local_xz_to_cell,
    validate_metadata,
    metadata_json,
    validate_npz_archive,
    validate_raster_array,
    validate_heightmap_array,
    sha256_file,
    validate_source_fingerprint,
    build_generation_manifest,
    validate_generation_manifest,
    generation_manifest_from_archive,
    runtime_fingerprint,
)

import numpy as np


class RasterContractTests(unittest.TestCase):
    def test_canonical_metadata_matches_1200_grid(self):
        self.assertEqual([], validate_metadata(canonical_metadata(), (1200, 1200)))

    def test_shape_order_is_z_then_x(self):
        self.assertEqual([], validate_metadata(canonical_metadata(), (1200, 1200)))
        self.assertTrue(validate_metadata(canonical_metadata(), (1200, 1200, 3)))

    def test_missing_metadata_is_rejected(self):
        errors = validate_metadata({"grid_id": "LOCAL_XZ_1200"})
        self.assertIn("missing metadata field: width", errors)

    def test_wrong_axis_direction_is_rejected(self):
        metadata = canonical_metadata()
        metadata["row_axis"] = "-Z"
        self.assertIn("invalid metadata field: row_axis", validate_metadata(metadata))

    def test_wrong_grid_size_is_rejected(self):
        metadata = canonical_metadata()
        metadata["width"] = 1024
        self.assertIn("invalid metadata field: width", validate_metadata(metadata))

    def test_local_coordinates_map_to_column_row(self):
        self.assertEqual((12, 34), local_xz_to_cell(12, 34))

    def test_python_round_ties_to_even_are_explicit(self):
        self.assertEqual((2, 4), local_xz_to_cell(2.5, 3.5))

    def test_last_valid_cell_is_accepted(self):
        self.assertEqual((1199, 1199), local_xz_to_cell(1199, 1199))

    def test_coordinate_at_1200_is_outside_raster(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            local_xz_to_cell(1200, 600)

    def test_boolean_coordinate_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "finite number"):
            local_xz_to_cell(True, 2)

    def test_non_finite_coordinate_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "finite number"):
            local_xz_to_cell(float("nan"), 2)


    def test_metadata_json_round_trips(self):
        import json
        self.assertEqual(canonical_metadata(), json.loads(metadata_json()))

    def test_raster_array_requires_exact_grid_shape(self):
        self.assertEqual([], validate_raster_array(np.zeros((1200, 1200)), "land"))
        self.assertTrue(validate_raster_array(np.zeros((1200, 1199)), "land"))

    def test_npz_archive_accepts_valid_metadata_and_required_arrays(self):
        class Archive:
            files = ["raster_metadata", "land", "river_mask", "lake_mask"]
            values = {
                "raster_metadata": np.asarray(metadata_json()),
                "land": np.zeros((1200, 1200), dtype=bool),
                "river_mask": np.zeros((1200, 1200), dtype=bool),
                "lake_mask": np.zeros((1200, 1200), dtype=bool),
            }
            def __getitem__(self, key):
                return self.values[key]
        metadata, errors = validate_npz_archive(Archive(), ("land", "river_mask", "lake_mask"))
        self.assertEqual(canonical_metadata(), metadata)
        self.assertEqual([], errors)

    def test_npz_archive_rejects_missing_metadata(self):
        class Archive:
            files = ["land"]
            def __getitem__(self, key):
                return np.zeros((1200, 1200), dtype=bool)
        _, errors = validate_npz_archive(Archive(), ("land",))
        self.assertIn("missing required raster_metadata", errors)

    def test_npz_archive_rejects_wrong_raster_shape(self):
        class Archive:
            files = ["raster_metadata", "land"]
            values = {
                "raster_metadata": np.asarray(metadata_json()),
                "land": np.zeros((1199, 1200), dtype=bool),
            }
            def __getitem__(self, key):
                return self.values[key]
        _, errors = validate_npz_archive(Archive(), ("land",))
        self.assertTrue(any("shape must be (1200, 1200)" in error for error in errors))

    def test_npz_archive_rejects_missing_required_array(self):
        class Archive:
            files = ["raster_metadata", "land"]
            def __getitem__(self, key):
                if key == "raster_metadata":
                    return np.asarray(metadata_json())
                return np.zeros((1200, 1200), dtype=bool)
        _, errors = validate_npz_archive(Archive(), ("land", "river_mask"))
        self.assertIn("missing arrays: river_mask", errors)


    def test_real_npz_round_trip_with_embedded_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "layers.npz"
            np.savez_compressed(
                path,
                raster_metadata=np.asarray(metadata_json()),
                land=np.zeros((1200, 1200), dtype=bool),
                river_mask=np.zeros((1200, 1200), dtype=bool),
                lake_mask=np.zeros((1200, 1200), dtype=bool),
            )
            with np.load(path, allow_pickle=False) as archive:
                metadata, errors = validate_npz_archive(
                    archive, ("land", "river_mask", "lake_mask")
                )
            self.assertEqual(canonical_metadata(), metadata)
            self.assertEqual([], errors)


    def test_heightmap_requires_uint16_and_exact_grid_shape(self):
        valid = np.zeros((1200, 1200), dtype=np.uint16)
        self.assertEqual([], validate_heightmap_array(valid))
        self.assertTrue(validate_heightmap_array(np.zeros((1200, 1200), dtype=np.uint8)))
        self.assertTrue(validate_heightmap_array(np.zeros((1199, 1200), dtype=np.uint16)))


    def test_sha256_file_matches_known_digest(self):
        import hashlib
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.png"
            path.write_bytes(b"therian-heightmap-fixture")
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), sha256_file(path))

    def test_source_fingerprint_matches_metadata(self):
        digest = "a" * 64
        metadata = canonical_metadata()
        metadata["source_heightmap_sha256"] = digest
        self.assertEqual([], validate_source_fingerprint(metadata, digest))

    def test_source_fingerprint_rejects_different_input(self):
        metadata = canonical_metadata()
        metadata["source_heightmap_sha256"] = "a" * 64
        self.assertIn(
            "source heightmap fingerprint does not match natural-layer archive",
            validate_source_fingerprint(metadata, "b" * 64),
        )

    def test_source_fingerprint_rejects_missing_or_malformed_hash(self):
        self.assertTrue(validate_source_fingerprint(canonical_metadata(), "a" * 64))
        metadata = canonical_metadata()
        metadata["source_heightmap_sha256"] = "not-a-hash"
        self.assertTrue(validate_source_fingerprint(metadata, "a" * 64))

    def test_metadata_json_can_embed_source_fingerprint(self):
        import json
        digest = "c" * 64
        self.assertEqual(digest, json.loads(metadata_json(digest))["source_heightmap_sha256"])


    def test_generation_manifest_is_deterministic(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = {"heightmap": root / "height.png", "outline": root / "outline.geojson"}
            files["heightmap"].write_bytes(b"height")
            files["outline"].write_text('{"type":"Feature"}', encoding="utf-8")
            first = build_generation_manifest(files, {"river_threshold": 2600})
            second = build_generation_manifest(files, {"river_threshold": 2600})
            self.assertEqual(first, second)
            self.assertEqual([], validate_generation_manifest(first, files, {"river_threshold": 2600}))

    def test_generation_manifest_rejects_changed_source(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "height.png"
            path.write_bytes(b"height-a")
            manifest = build_generation_manifest({"heightmap": path}, {"seed": 1})
            path.write_bytes(b"height-b")
            self.assertIn(
                "generation manifest source files do not match current inputs",
                validate_generation_manifest(manifest, {"heightmap": path}),
            )

    def test_generation_manifest_rejects_changed_parameters(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "atlas.geojson"
            path.write_text("{}", encoding="utf-8")
            manifest = build_generation_manifest({"atlas": path}, {"threshold": 10})
            self.assertIn(
                "generation manifest parameters do not match current configuration",
                validate_generation_manifest(manifest, expected_parameters={"threshold": 11}),
            )

    def test_generation_manifest_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "atlas.geojson"
            path.write_text("{}", encoding="utf-8")
            manifest = build_generation_manifest({"atlas": path}, {})
            manifest["parameters"]["threshold"] = 999
            self.assertIn("generation manifest self-hash mismatch", validate_generation_manifest(manifest))

    def test_generation_manifest_archive_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "layers.npz"
            source = Path(directory) / "height.png"
            source.write_bytes(b"height")
            manifest = build_generation_manifest({"heightmap": source}, {"seed": 42})
            np.savez_compressed(path, generation_manifest=np.asarray(
                __import__("json").dumps(manifest, sort_keys=True, separators=(",", ":"))
            ))
            with np.load(path, allow_pickle=False) as archive:
                loaded, errors = generation_manifest_from_archive(archive)
            self.assertEqual(manifest, loaded)
            self.assertEqual([], errors)

    def test_generation_manifest_archive_rejects_missing_member(self):
        class Archive:
            files = ["raster_metadata"]
            def __getitem__(self, key):
                raise KeyError(key)
        manifest, errors = generation_manifest_from_archive(Archive())
        self.assertIsNone(manifest)
        self.assertIn("missing required generation_manifest", errors)


    def test_generation_manifest_records_exact_runtime_versions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "height.png"
            path.write_bytes(b"height")
            manifest = build_generation_manifest({"heightmap": path}, {"tree_seed": 20261212})
            self.assertEqual(runtime_fingerprint(), manifest["runtime"])
            self.assertEqual({"numpy", "scipy", "Pillow"}, set(manifest["runtime"]["packages"]))
            self.assertEqual([], validate_generation_manifest(manifest, expected_runtime=True))

    def test_generation_manifest_rejects_runtime_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "height.png"
            path.write_bytes(b"height")
            manifest = build_generation_manifest({"heightmap": path}, {})
            manifest["runtime"]["packages"]["numpy"] = "0.0-test"
            import hashlib, json
            payload = {key: manifest[key] for key in ("schema_version", "grid", "sources", "parameters", "runtime")}
            canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            manifest["manifest_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            self.assertIn(
                "generation manifest runtime does not match current Python/dependency versions",
                validate_generation_manifest(manifest, expected_runtime=True),
            )

    def test_generation_manifest_rejects_missing_runtime_fingerprint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "height.png"
            path.write_bytes(b"height")
            manifest = build_generation_manifest({"heightmap": path}, {})
            del manifest["runtime"]
            self.assertIn("generation manifest missing fields: runtime", validate_generation_manifest(manifest))


if __name__ == "__main__":
    unittest.main()
