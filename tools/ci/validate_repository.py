#!/usr/bin/env python3
"""Validate local Markdown links and repository JSON resources without third-party packages."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {".git", ".gradle", "build", "output", "__pycache__"}
MARKDOWN_LINK = re.compile(r"!?(?:\[[^\]]*\])\(([^)]+)\)")
FENCED_BLOCK = re.compile(r"(?ms)^\s*```.*?^\s*```\s*$")


def tracked_candidates(suffixes: set[str]):
    for path in ROOT.rglob("*"):
        if (not path.is_file() and not path.is_symlink()) or path.suffix.lower() not in suffixes:
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        yield path


def validate_markdown_links() -> list[str]:
    errors: list[str] = []
    for source in tracked_candidates({".md"}):
        if source.is_symlink():
            errors.append(
                f"{source.relative_to(ROOT)}: Markdown source must not be a symbolic link"
            )
            continue
        text = source.read_text(encoding="utf-8")
        text = FENCED_BLOCK.sub("", text)
        for match in MARKDOWN_LINK.finditer(text):
            raw = match.group(1).strip()
            if not raw or raw.startswith("<"):
                raw = raw[1:].split(">", 1)[0] if raw.startswith("<") and ">" in raw else raw
            else:
                raw = raw.split(maxsplit=1)[0]
            parsed = urlsplit(raw)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            target_text = unquote(parsed.path)
            target = (ROOT / target_text.lstrip("/")) if target_text.startswith("/") else (source.parent / target_text)
            target = target.resolve()
            line = text.count("\n", 0, match.start()) + 1
            try:
                target.relative_to(ROOT)
            except ValueError:
                errors.append(
                    f"{source.relative_to(ROOT)}:{line}: local link escapes repository: {raw}"
                )
                continue
            if not target.exists():
                errors.append(
                    f"{source.relative_to(ROOT)}:{line}: broken local link: {raw}"
                )
    return errors


def validate_json_resources() -> list[str]:
    errors: list[str] = []
    for source in tracked_candidates({".json", ".geojson", ".mcmeta"}):
        if source.is_symlink():
            errors.append(
                f"{source.relative_to(ROOT)}: JSON resource must not be a symbolic link"
            )
            continue
        try:
            json.loads(source.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            errors.append(f"{source.relative_to(ROOT)}: invalid JSON resource: {exc}")
    return errors


def main() -> int:
    errors = validate_markdown_links() + validate_json_resources()
    if errors:
        print("\n".join(errors))
        print(f"Repository validation failed: {len(errors)} issue(s).")
        return 1
    markdown_count = sum(1 for _ in tracked_candidates({".md"}))
    json_count = sum(1 for _ in tracked_candidates({".json", ".geojson", ".mcmeta"}))
    print(
        "Repository validation passed: "
        f"{markdown_count} Markdown files and {json_count} JSON resources checked."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
