from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[1] / "validate_surface_first_heightmap.py"
SPEC = importlib.util.spec_from_file_location("validate_surface_first_heightmap", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SurfaceFirstHeightmapValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.heightmap = self.root / "heightmap.png"
        self.outline = self.root / "outline.geojson"
        Image.fromarray(np.zeros((1200, 1200), dtype=np.uint16)).save(self.heightmap)

    def write_outline(self, ring: list[list[int]]) -> None:
        document = {
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {},
        }
        self.outline.write_text(json.dumps(document), encoding="utf-8")

    def test_returns_error_when_outline_contains_no_land(self) -> None:
        self.write_outline([
            [-100, -100], [-50, -100], [-50, -50], [-100, -50], [-100, -100]
        ])

        errors = MODULE.validate(self.heightmap, self.outline)

        self.assertIn("Source coastline contains no land pixels", errors)

    def test_returns_error_when_outline_contains_no_ocean(self) -> None:
        self.write_outline([
            [0, 0], [0, 1199], [1199, 1199], [1199, 0], [0, 0]
        ])

        errors = MODULE.validate(self.heightmap, self.outline)

        self.assertIn("Source coastline leaves no ocean pixels", errors)

    def test_returns_error_for_unreadable_heightmap(self) -> None:
        missing = self.root / "missing.png"

        errors = MODULE.validate(missing, self.outline)

        self.assertTrue(any("Cannot read heightmap image" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
