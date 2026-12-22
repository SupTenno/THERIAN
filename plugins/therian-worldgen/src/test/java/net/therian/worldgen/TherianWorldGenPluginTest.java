package net.therian.worldgen;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class TherianWorldGenPluginTest {
    @TempDir
    Path directory;

    @Test
    void acceptsDefaultAndConfiguredContinentGeneratorIds() {
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId(null));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId(""));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId("   "));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId("continent-01"));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId("CONTINENT-01"));
    }

    @Test
    void rejectsUnknownGeneratorIdsWithoutNeedingBundleInitialization() {
        assertFalse(TherianWorldGenPlugin.supportsGeneratorId("unknown"));
        assertFalse(TherianWorldGenPlugin.supportsGeneratorId("../terrain.bundle"));
        assertFalse(TherianWorldGenPlugin.supportsGeneratorId("continent-02"));
    }

    @Test
    void resolvesOnlyDirectWorldFoldersInsideARegularContainer() throws IOException {
        Path container = Files.createDirectory(directory.resolve("worlds"));
        assertEquals(container.resolve("therian"),
                TherianWorldGenPlugin.resolveWorldFolder(container, "therian"));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, "../outside"));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, "nested/world"));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, ""));
    }

    @Test
    void rejectsSymlinkedWorldContainerBeforeCreatingWorldFolder() throws IOException {
        Path realContainer = Files.createDirectory(directory.resolve("real-worlds"));
        Path linkedContainer = directory.resolve("linked-worlds");
        try {
            Files.createSymbolicLink(linkedContainer, realContainer);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            org.junit.jupiter.api.Assumptions.abort(
                    "Directory symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(linkedContainer, "therian"));
        assertFalse(Files.exists(realContainer.resolve("therian")));
    }

    @Test
    void rejectsSymlinkedWorldFolderInsideValidContainer() throws IOException {
        Path container = Files.createDirectory(directory.resolve("world-container"));
        Path realWorld = Files.createDirectory(directory.resolve("real-world"));
        Path linkedWorld = container.resolve("therian");
        try {
            Files.createSymbolicLink(linkedWorld, realWorld);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            org.junit.jupiter.api.Assumptions.abort(
                    "Directory symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, "therian"));
        assertTrue(Files.isDirectory(realWorld));
        assertFalse(Files.exists(realWorld.resolve("therian")));
    }
}
