#!/usr/bin/env python3
"""Regression tests for repository-local Markdown link validation."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import validate_repository


class ValidateMarkdownLinksTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.root = self.base / "repository"
        self.root.mkdir()
        self.docs = self.root / "docs"
        self.docs.mkdir()
        self.source = self.docs / "guide.md"

    def validate(self) -> list[str]:
        def candidates(suffixes: set[str]):
            return (
                path for path in self.root.rglob("*")
                if path.is_file() and path.suffix.lower() in suffixes
            )

        with (
            patch.object(validate_repository, "ROOT", self.root),
            patch.object(validate_repository, "tracked_candidates", candidates),
        ):
            return validate_repository.validate_markdown_links()

    def test_accepts_existing_link_inside_repository(self) -> None:
        target = self.docs / "setup.md"
        target.write_text("# Setup\n", encoding="utf-8")
        self.source.write_text("[setup](setup.md)\n", encoding="utf-8")

        self.assertEqual([], self.validate())

    def test_rejects_existing_target_outside_repository(self) -> None:
        outside = self.base / "outside.md"
        outside.write_text("# Outside\n", encoding="utf-8")
        self.source.write_text("[outside](../../outside.md)\n", encoding="utf-8")

        errors = self.validate()

        self.assertEqual(1, len(errors))
        self.assertIn("local link escapes repository", errors[0])

    def test_rejects_symlink_that_resolves_outside_repository(self) -> None:
        outside = self.base / "outside.md"
        outside.write_text("# Outside\n", encoding="utf-8")
        link = self.docs / "outside.md"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError) as exception:
            self.skipTest(f"Symlinks unavailable: {exception}")
        self.source.write_text("[outside](outside.md)\n", encoding="utf-8")

        errors = self.validate()

        self.assertEqual(1, len(errors))
        self.assertIn("local link escapes repository", errors[0])

    def test_rejects_symlinked_markdown_source(self) -> None:
        outside = self.base / "outside.md"
        outside.write_text("[secret](secret.md)\n", encoding="utf-8")
        link = self.docs / "linked.md"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError) as exception:
            self.skipTest(f"Symlinks unavailable: {exception}")

        errors = self.validate()

        self.assertEqual(1, len(errors))
        self.assertIn("Markdown source must not be a symbolic link", errors[0])


class ValidateJsonResourcesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.root = self.base / "repository"
        self.root.mkdir()
        self.outside = self.base / "outside.json"
        self.outside.write_text('{"external": true}', encoding="utf-8")

    def test_rejects_symlinked_json_resource(self) -> None:
        link = self.root / "linked.json"
        try:
            link.symlink_to(self.outside)
        except (OSError, NotImplementedError) as exception:
            self.skipTest(f"Symlinks unavailable: {exception}")

        def candidates(suffixes: set[str]):
            return (
                path for path in self.root.rglob("*")
                if (path.is_file() or path.is_symlink())
                and path.suffix.lower() in suffixes
            )

        with (
            patch.object(validate_repository, "ROOT", self.root),
            patch.object(validate_repository, "tracked_candidates", candidates),
        ):
            errors = validate_repository.validate_json_resources()

        self.assertEqual(1, len(errors))
        self.assertIn("JSON resource must not be a symbolic link", errors[0])


if __name__ == "__main__":
    unittest.main()
