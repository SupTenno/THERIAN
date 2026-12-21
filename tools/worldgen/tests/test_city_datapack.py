from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "package_adventurers_city_datapack.py"
)
SPEC = importlib.util.spec_from_file_location("city_datapack", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class CityDatapackPackagingTests(unittest.TestCase):
    def test_build_pack_writes_function_and_1211_metadata(self) -> None:
        function = "# test function\nsay THERIAN\n"
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "datapack"
            count = MODULE.build_pack(output, function)

            function_path = (
                output / "data" / "therian" / "function"
                / "adventurers_city_skeleton.mcfunction"
            )
            self.assertEqual(function_path.read_text(encoding="utf-8"), function)
            self.assertEqual(count, 2)

            metadata = json.loads(
                (output / "pack.mcmeta").read_text(encoding="utf-8")
            )
            self.assertEqual(metadata["pack"]["min_format"], [94, 1])
            self.assertEqual(metadata["pack"]["max_format"], [94, 1])
            self.assertTrue(metadata["pack"]["description"])

    def test_empty_function_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaises(ValueError):
                MODULE.build_pack(Path(temp_dir) / "datapack", "")


if __name__ == "__main__":
    unittest.main()
