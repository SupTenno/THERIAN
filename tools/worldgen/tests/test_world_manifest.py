from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build_world_manifest import ARTIFACTS, build_manifest, validate_manifest
from validate_world_manifest import validate_file

SCHEMA_PATH = Path(__file__).resolve().parents[3] / "world-generation/schema/world-manifest-1.0.0.schema.json"


class WorldManifestTests(unittest.TestCase):
    def test_published_world_schemas_are_valid_draft_2020_12_schemas(self) -> None:
        for schema_name in (
            "world-manifest-1.0.0.schema.json",
            "world-geography-1.0.0.schema.json",
        ):
            schema = json.loads((SCHEMA_PATH.parent / schema_name).read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema)
            if schema_name == "world-geography-1.0.0.schema.json":
                required = set(schema["required"])
                self.assertTrue({
                    "continents", "regions", "water_features",
                    "sites", "routes", "object_placements",
                }.issubset(required))

    def create_artifacts(self, root: Path) -> None:
        for relative in ARTIFACTS.values():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"artifact")

        (root / ARTIFACTS["heightmap_metadata"]).write_text(json.dumps({
            "seed": 20261212, "resolution": [1200, 1200]
        }), encoding="utf-8")
        (root / ARTIFACTS["natural_layers_qa"]).write_text(json.dumps({
            "all_land_cells_have_drainage": True,
            "river_mouths_reach_coast": True,
            "uphill_flow_violations": 0,
            "regions": [{
                "id": "REG-CENTRAL-PLAINS",
                "name": "Central Plains",
                "base_biome": "minecraft:plains"
            }]
        }), encoding="utf-8")
        (root / ARTIFACTS["terrain_bundle_manifest"]).write_text(json.dumps({
            "resolution": [1200, 1200],
            "world_origin": [0, 0],
            "sea_level_y": 63,
            "world_height": {"min_y": -64, "max_y_exclusive": 320},
            "format_version": 1
        }), encoding="utf-8")
        (root / ARTIFACTS["buildability_sites"]).write_text(json.dumps({
            "metadata": {"status": "planning_candidates_only"}
        }), encoding="utf-8")
        (root / ARTIFACTS["spatial_annotations"]).write_text(json.dumps({
            "metadata": {"coordinate_system": "LOCAL_XZ_1200", "status": "planning_annotations_only"}
        }), encoding="utf-8")

    def test_manifest_is_deterministic_and_contains_all_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.create_artifacts(root)
            first = build_manifest(root, "therian", "continent-01", 0, 0)
            second = build_manifest(root, "therian", "continent-01", 0, 0)
            self.assertEqual(first, second)
            self.assertEqual(set(first["artifacts"]), set(ARTIFACTS))
            self.assertEqual(first["seed"], 20261212)
            self.assertEqual(first["regions"][0]["region_id"], "REG-CENTRAL-PLAINS")
            self.assertEqual(validate_manifest(first), [])

    def test_manifest_rejects_unapproved_status(self) -> None:
        manifest = {
            "schema_version": "1.0.0",
            "world_id": "therian",
            "continent_id": "continent-01",
            "seed": 1,
            "coordinate_system": {
                "world": "MINECRAFT_XZ", "raster": "LOCAL_XZ",
                "origin_x": 0, "origin_z": 0, "width": 10, "height": 10,
                "column_axis": "positive_x", "row_axis": "positive_z"
            },
            "vertical_reference": {"axis": "MINECRAFT_Y"},
            "regions": [{"region_id": "r1"}],
            "artifacts": {key: {"path": value, "sha256": "0" * 64} for key, value in ARTIFACTS.items()},
            "quality": {},
            "status": "approved"
        }
        self.assertTrue(any("candidate_only" in error for error in validate_manifest(manifest)))

    def test_validator_detects_modified_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.create_artifacts(root)
            manifest = build_manifest(root, "therian", "continent-01", 0, 0)
            manifest_path = root / "world-manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            target = root / ARTIFACTS["terrain_bundle"]
            target.write_bytes(b"modified")
            errors = validate_file(root, manifest_path, SCHEMA_PATH)
            self.assertTrue(any("SHA-256 mismatch: terrain_bundle" in error for error in errors))

    def test_validator_applies_the_published_json_schema(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.create_artifacts(root)
            manifest = build_manifest(root, "therian", "continent-01", 0, 0)
            manifest["status"] = "approved"
            manifest_path = root / "world-manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            errors = validate_file(root, manifest_path, SCHEMA_PATH)
            self.assertTrue(any("JSON Schema violation" in error and "status" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
