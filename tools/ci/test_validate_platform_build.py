from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import validate_platform_build

from validate_platform_build import validate


class PlatformBuildValidationTest(unittest.TestCase):
    def make_repository(self, root: Path) -> None:
        (root / "gradle").mkdir()
        wrapper_dir = root / "gradle" / "wrapper"
        wrapper_dir.mkdir()
        (wrapper_dir / "gradle-wrapper.jar").write_bytes(b"test-wrapper-jar")
        (wrapper_dir / "gradle-wrapper.properties").write_text(
            chr(10).join((
                "distributionUrl=https\\://services.gradle.org/distributions/gradle-8.14.3-bin.zip",
                "distributionSha256Sum=bd71102213493060956ec229d946beee57158dbd89d0e62b91bca0fa2c5f3531",
                "",
            )),
            encoding="utf-8",
        )
        (root / "gradlew").write_text("#!/bin/sh" + chr(10), encoding="utf-8")
        (root / "gradlew.bat").write_text("@echo off" + chr(13) + chr(10), encoding="utf-8")
        (root / "gradle" / "libs.versions.toml").write_text(
            '[versions]\njava="21"\npaper-api="1.21.11-R0.1-SNAPSHOT"\n'
            'junit="5.11.4"\nworldedit="7.3.19"\nplugin="0.1.0-SNAPSHOT"\n'
            '[libraries]\npaper-api={module="io.papermc.paper:paper-api",version.ref="paper-api"}\n'
            'junit-jupiter={module="org.junit.jupiter:junit-jupiter",version.ref="junit"}\n'
            'worldedit-bukkit={module="com.sk89q.worldedit:worldedit-bukkit",version.ref="worldedit"}\n',
            encoding="utf-8",
        )
        (root / "settings.gradle.kts").write_text(
            'includeBuild("plugins/therian-core")\n'
            'includeBuild("plugins/therian-worldgen")\n'
            'includeBuild("plugins/therian-structures")\n',
            encoding="utf-8",
        )
        for module, aliases in (
            ("therian-core", "libs.paper.api libs.junit.jupiter"),
            ("therian-worldgen", "libs.paper.api libs.junit.jupiter"),
            ("therian-structures", "libs.paper.api libs.junit.jupiter libs.worldedit.bukkit"),
        ):
            directory = root / "plugins" / module
            directory.mkdir(parents=True)
            (directory / "settings.gradle.kts").write_text(
                'dependencyResolutionManagement { versionCatalogs { create("libs") { '
                'from(files("../../gradle/libs.versions.toml")) } } }',
                encoding="utf-8",
            )
            (directory / "build.gradle.kts").write_text(
                f'{aliases}\nversion = libs.versions.plugin.get()\n'
                'JavaLanguageVersion.of(libs.versions.java.get().toInt())\n'
                'options.release.set(libs.versions.java.get().toInt())',
                encoding="utf-8",
            )
        (root / "build.gradle.kts").write_text(
            'GradleBuild\n' + ''.join(
                f'tasks.register("{task}")\n'
                for task in ("cleanAll", "testAll", "buildAll", "verifyAll")
            ),
            encoding="utf-8",
        )

    def validate_fixture(self, root: Path) -> list[str]:
        jar = root / "gradle" / "wrapper" / "gradle-wrapper.jar"
        with patch.object(validate_platform_build, "EXPECTED_WRAPPER_SHA256",
                          hashlib.sha256(jar.read_bytes()).hexdigest()):
            return validate(root)

    def test_accepts_shared_catalog_and_exact_module_graph(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_repository(root)
            self.assertEqual([], self.validate_fixture(root))

    def test_rejects_unpinned_gradle_distribution(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_repository(root)
            path = root / "gradle" / "wrapper" / "gradle-wrapper.properties"
            path.write_text(path.read_text(encoding="utf-8").replace("gradle-8.14.3-bin.zip", "gradle-8.14.2-bin.zip"),
                            encoding="utf-8")
            self.assertTrue(any("pinned Gradle 8.14.3" in error for error in self.validate_fixture(root)))

    def test_rejects_modified_wrapper_jar(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_repository(root)
            path = root / "gradle" / "wrapper" / "gradle-wrapper.jar"
            expected_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
            path.write_bytes(b"modified")
            with patch.object(validate_platform_build, "EXPECTED_WRAPPER_SHA256", expected_sha256):
                errors = validate(root)
            self.assertTrue(any("Wrapper JAR SHA-256" in error for error in errors))

    def test_rejects_a_second_worldedit_dependency_in_core(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_repository(root)
            path = root / "plugins" / "therian-core" / "build.gradle.kts"
            path.write_text(path.read_text(encoding="utf-8") + "\nlibs.worldedit.bukkit\n", encoding="utf-8")
            self.assertTrue(any("unexpected dependency alias libs.worldedit.bukkit" in error
                                for error in self.validate_fixture(root)))

    def test_rejects_wrong_worldedit_version(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_repository(root)
            path = root / "gradle" / "libs.versions.toml"
            path.write_text(path.read_text(encoding="utf-8").replace('worldedit="7.3.19"', 'worldedit="7.4.6"'),
                            encoding="utf-8")
            self.assertTrue(any("Version catalog 'worldedit'" in error for error in self.validate_fixture(root)))


if __name__ == "__main__":
    unittest.main()
