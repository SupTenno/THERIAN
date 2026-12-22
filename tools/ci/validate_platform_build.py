#!/usr/bin/env python3
"""Validate the shared Gradle catalog and first-party Paper plugin build graph."""
from __future__ import annotations

import argparse
import hashlib
import re
import tomllib
from pathlib import Path

MODULES = {
    "therian-core": {
        "path": "plugins/therian-core",
        "required_aliases": ("libs.paper.api", "libs.junit.jupiter"),
        "forbidden_aliases": ("libs.worldedit.bukkit",),
    },
    "therian-worldgen": {
        "path": "plugins/therian-worldgen",
        "required_aliases": ("libs.paper.api", "libs.junit.jupiter"),
        "forbidden_aliases": ("libs.worldedit.bukkit",),
    },
    "therian-structures": {
        "path": "plugins/therian-structures",
        "required_aliases": ("libs.paper.api", "libs.junit.jupiter", "libs.worldedit.bukkit"),
        "forbidden_aliases": (),
    },
}


def validate(root: Path) -> list[str]:
    errors: list[str] = []

    wrapper_properties = root / "gradle" / "wrapper" / "gradle-wrapper.properties"
    wrapper_jar = root / "gradle" / "wrapper" / "gradle-wrapper.jar"
    wrapper_scripts = (root / "gradlew", root / "gradlew.bat")
    try:
        properties = dict(
            line.split("=", 1)
            for line in wrapper_properties.read_text(encoding="utf-8").splitlines()
            if line and not line.startswith("#") and "=" in line
        )
    except OSError as exc:
        return [f"Cannot read Gradle Wrapper properties: {exc}"]

    expected_distribution = "https\\://services.gradle.org/distributions/gradle-8.14.3-bin.zip"
    expected_distribution_sha256 = "bd71102213493060956ec229d946beee57158dbd89d0e62b91bca0fa2c5f3531"
    expected_wrapper_sha256 = "7d3a4ac4de1c32b59bc6a4eb8ecb8e612ccd0cf1ae1e99f66902da64df296172"
    if properties.get("distributionUrl") != expected_distribution:
        errors.append("Gradle Wrapper must use the pinned Gradle 8.14.3 binary distribution")
    if properties.get("distributionSha256Sum") != expected_distribution_sha256:
        errors.append("Gradle Wrapper distribution SHA-256 does not match the official Gradle 8.14.3 checksum")
    try:
        actual_wrapper_sha256 = hashlib.sha256(wrapper_jar.read_bytes()).hexdigest()
    except OSError as exc:
        errors.append(f"Cannot read Gradle Wrapper JAR: {exc}")
    else:
        if actual_wrapper_sha256 != expected_wrapper_sha256:
            errors.append("Gradle Wrapper JAR SHA-256 does not match the official Gradle 8.14.3 checksum")
    for script in wrapper_scripts:
        if not script.is_file():
            errors.append(f"Gradle Wrapper script is missing: {script.name}")
    if errors:
        return errors
    catalog_path = root / "gradle" / "libs.versions.toml"
    try:
        catalog = tomllib.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return [f"Cannot read shared version catalog: {exc}"]

    versions = catalog.get("versions", {})
    expected_versions = {
        "java": "21",
        "paper-api": "1.21.11-R0.1-SNAPSHOT",
        "junit": "5.11.4",
        "worldedit": "7.3.19",
        "plugin": "0.1.0-SNAPSHOT",
    }
    for key, expected in expected_versions.items():
        if str(versions.get(key, "")) != expected:
            errors.append(f"Version catalog {key!r} must be {expected!r}")

    libraries = catalog.get("libraries", {})
    expected_libraries = {
        "paper-api": ("io.papermc.paper:paper-api", "paper-api"),
        "junit-jupiter": ("org.junit.jupiter:junit-jupiter", "junit"),
        "worldedit-bukkit": ("com.sk89q.worldedit:worldedit-bukkit", "worldedit"),
    }
    for alias, (module, version_ref) in expected_libraries.items():
        entry = libraries.get(alias, {})
        if entry.get("module") != module or entry.get("version", {}).get("ref") != version_ref:
            errors.append(f"Library alias {alias!r} must reference {module!r} via {version_ref!r}")

    root_settings = root / "settings.gradle.kts"
    try:
        settings_text = root_settings.read_text(encoding="utf-8")
    except OSError as exc:
        return errors + [f"Cannot read root settings.gradle.kts: {exc}"]
    included = re.findall(r'includeBuild\("([^"]+)"\)', settings_text)
    expected_paths = sorted(module["path"] for module in MODULES.values())
    if sorted(included) != expected_paths:
        errors.append(f"Root composite build must include exactly: {expected_paths}")

    for module, config in MODULES.items():
        directory = root / config["path"]
        settings_file = directory / "settings.gradle.kts"
        build_file = directory / "build.gradle.kts"
        try:
            module_settings = settings_file.read_text(encoding="utf-8")
            build_text = build_file.read_text(encoding="utf-8")
        except OSError as exc:
            errors.append(f"{module}: missing Gradle configuration: {exc}")
            continue
        if 'from(files("../../gradle/libs.versions.toml"))' not in module_settings:
            errors.append(f"{module}: standalone settings must load the shared version catalog")
        for alias in config["required_aliases"]:
            if alias not in build_text:
                errors.append(f"{module}: missing dependency/toolchain alias {alias}")
        for alias in config["forbidden_aliases"]:
            if alias in build_text:
                errors.append(f"{module}: unexpected dependency alias {alias}")
        if 'JavaLanguageVersion.of(libs.versions.java.get().toInt())' not in build_text:
            errors.append(f"{module}: Java toolchain must use the shared Java version")
        if 'options.release.set(libs.versions.java.get().toInt())' not in build_text:
            errors.append(f"{module}: Java release must use the shared Java version")
        if 'version = libs.versions.plugin.get()' not in build_text:
            errors.append(f"{module}: plugin version must use the shared version catalog")

    root_build = root / "build.gradle.kts"
    if root_build.exists():
        build_text = root_build.read_text(encoding="utf-8")
        for task in ("cleanAll", "testAll", "buildAll", "verifyAll"):
            if f'tasks.register("{task}")' not in build_text:
                errors.append(f"Root build is missing aggregate task {task}")
        if "GradleBuild" not in build_text:
            errors.append("Root build must orchestrate independent plugin builds")
    else:
        errors.append("Root build.gradle.kts is missing")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    errors = validate(args.root)
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print("THERIAN platform build graph and shared dependency catalog are consistent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
