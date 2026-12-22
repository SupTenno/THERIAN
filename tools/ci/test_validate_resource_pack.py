#!/usr/bin/env python3
"""Regression tests for resource-pack metadata and path validation."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import validate_resource_pack


class ValidateResourcePackTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.pack = self.base / "resource-pack"
        self.assets = self.pack / "assets"
        self.namespace = self.assets / "therian"
        self.namespace.mkdir(parents=True)
        metadata = {
            "pack": {
                "description": "Test pack",
                "min_format": [75, 0],
                "max_format": [75, 0],
            }
        }
        (self.pack / "pack.mcmeta").write_text(
            json.dumps(metadata), encoding="utf-8"
        )

    def run_validator(self) -> tuple[int, str]:
        output = io.StringIO()
        with patch.object(validate_resource_pack, "PACK_ROOT", self.pack):
            with contextlib.redirect_stdout(output):
                result = validate_resource_pack.main()
        return result, output.getvalue()

    def test_accepts_valid_pack_with_regular_asset(self) -> None:
        (self.namespace / "example.png").write_bytes(b"test")

        result, output = self.run_validator()

        self.assertEqual(0, result)
        self.assertIn("Resource asset files checked: 1", output)

    def test_rejects_symlinked_namespace_directory(self) -> None:
        outside = self.base / "outside"
        outside.mkdir()
        self.namespace.rmdir()
        try:
            self.namespace.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError) as exception:
            self.skipTest(f"Symlinks unavailable: {exception}")

        result, output = self.run_validator()

        self.assertEqual(1, result)
        self.assertIn("must not be symbolic links", output)

    def test_rejects_symlinked_asset_file(self) -> None:
        outside = self.base / "outside.png"
        outside.write_bytes(b"outside")
        link = self.namespace / "outside.png"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError) as exception:
            self.skipTest(f"Symlinks unavailable: {exception}")

        result, output = self.run_validator()

        self.assertEqual(1, result)
        self.assertIn("outside.png", output)
        self.assertIn("symlinks are forbidden", output)


if __name__ == "__main__":
    unittest.main()
