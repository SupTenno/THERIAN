#!/usr/bin/env python3
"""Validate the shared Gradle catalog and first-party Paper plugin build graph."""
from __future__ import annotations

import argparse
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
    if 'rootProject.name = "therian-platform"' not in settings_text:
        errors.append("Root build must declare the therian-platform aggregator project")
    if "includeBuild(" in settings_text:
        errors.append("Root aggregator must not include plugin builds a second time; use GradleBuild tasks only")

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

    wrapper_properties = root / "gradle" / "wrapper" / "gradle-wrapper.properties"
    wrapper_jar = root / "gradle" / "wrapper" / "gradle-wrapper.jar"
    unix_wrapper = root / "gradlew"
    windows_wrapper = root / "gradlew.bat"
    if not wrapper_properties.exists() or not wrapper_jar.exists():
        errors.append("Pinned Gradle Wrapper JAR and properties are required")
    else:
        properties_text = wrapper_properties.read_text(encoding="utf-8")
        expected_url = "distributionUrl=https" + chr(92) + "://services.gradle.org/distributions/gradle-8.14.3-bin.zip"
        if expected_url not in properties_text:
            errors.append("Gradle Wrapper distribution must be pinned to 8.14.3")
        if "distributionSha256Sum=bd71102213493060956ec229d946beee57158dbd89d0e62b91bca0fa2c5f3531" not in properties_text:
            errors.append("Gradle Wrapper distribution SHA-256 is missing or incorrect")
    if not unix_wrapper.exists() or not windows_wrapper.exists():
        errors.append("Both Unix and Windows Gradle Wrapper scripts are required")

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
