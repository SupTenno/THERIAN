#!/usr/bin/env python3
"""Check that WorldGen's imported third-party modules are declared in requirements.txt."""
from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

IMPORT_TO_DISTRIBUTION = {
    "PIL": "pillow",
    "numpy": "numpy",
    "scipy": "scipy",
}


def requirement_names(path: Path) -> set[str]:
    names: set[str] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith(("-", "--")):
            continue
        match = re.match(r"([A-Za-z0-9][A-Za-z0-9_.-]*)", line)
        if match:
            names.add(re.sub(r"[-_.]+", "-", match.group(1)).lower())
    return names


def imported_top_levels(root: Path) -> set[str]:
    modules: set[str] = set()
    for path in root.rglob("*.py"):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, SyntaxError) as exc:
            raise ValueError(f"Cannot inspect {path}: {exc}") from exc
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split(".", 1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules.add(node.module.split(".", 1)[0])
    return modules


def validate(root: Path) -> list[str]:
    requirements = requirement_names(root / "requirements.txt")
    imports = imported_top_levels(root)
    local = {path.stem for path in root.rglob("*.py")}
    local.update(path.name for path in root.iterdir() if path.is_dir())
    local.update({"tools", "validate_spatial_annotations"})
    stdlib = set(sys.stdlib_module_names)
    errors: list[str] = []
    for module in sorted(imports - stdlib - local):
        distribution = IMPORT_TO_DISTRIBUTION.get(module)
        if distribution is None:
            errors.append(f"Unmapped third-party import: {module}")
        elif distribution not in requirements:
            errors.append(f"Import {module} requires undeclared distribution {distribution}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1] / "worldgen")
    args = parser.parse_args()
    errors = validate(args.root)
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print("WorldGen third-party imports are covered by requirements.txt.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
