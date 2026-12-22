from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from validate_python_dependencies import validate


class PythonDependencyValidationTest(unittest.TestCase):
    def test_accepts_declared_third_party_imports(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements.txt").write_text("numpy>=1.26\nPillow>=10\nscipy>=1.11\n", encoding="utf-8")
            (root / "generator.py").write_text("import numpy\nfrom PIL import Image\nimport scipy.ndimage\n", encoding="utf-8")
            self.assertEqual(validate(root), [])

    def test_rejects_undeclared_distribution(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements.txt").write_text("numpy>=1.26\n", encoding="utf-8")
            (root / "generator.py").write_text("import numpy\nfrom PIL import Image\n", encoding="utf-8")
            self.assertEqual(validate(root), ["Import PIL requires undeclared distribution pillow"])

    def test_rejects_unmapped_third_party_import(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements.txt").write_text("numpy>=1.26\n", encoding="utf-8")
            (root / "generator.py").write_text("import numpy\nimport unknown_package\n", encoding="utf-8")
            self.assertEqual(validate(root), ["Unmapped third-party import: unknown_package"])


if __name__ == "__main__":
    unittest.main()
