package net.therian.worldgen;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class TherianWorldGenPluginTest {
    @TempDir
    Path directory;

    @Test
    void acceptsOnlyTheConfiguredGeneratorId() {
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId(null));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId(""));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId("   "));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId("continent-01"));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId("CONTINENT-01"));
        org.junit.jupiter.api.Assertions.assertFalse(TherianWorldGenPlugin.supportsGeneratorId("unknown"));
        org.junit.jupiter.api.Assertions.assertFalse(TherianWorldGenPlugin.supportsGeneratorId("../terrain.bundle"));
    }

    @Test
    void createsWorldFolderOnlyBelowExistingContainer() throws Exception {
        Path container = Files.createDirectory(directory.resolve("worlds"));
        Path world = TherianWorldGenPlugin.prepareWorldFolder(container, "therian");
        assertEquals(container.resolve("therian").toAbsolutePath().normalize(), world);
        assertTrue(Files.isDirectory(world, java.nio.file.LinkOption.NOFOLLOW_LINKS));
    }

    @Test
    void rejectsSymlinkedWorldContainerBeforeCreatingWorldFolder() throws Exception {
        Path realContainer = Files.createDirectory(directory.resolve("real-worlds"));
        Path linkedContainer = directory.resolve("linked-worlds");
        try {
            Files.createSymbolicLink(linkedContainer, realContainer);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            org.junit.jupiter.api.Assumptions.abort(
                    "Symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.prepareWorldFolder(linkedContainer, "therian"));
        assertTrue(Files.notExists(realContainer.resolve("therian")));
    }

    @Test
    void rejectsWorldFolderSymlinkWithoutCreatingItsMissingTarget() throws Exception {
        Path container = Files.createDirectory(directory.resolve("worlds"));
        Path outside = Files.createDirectory(directory.resolve("outside"));
        Path missingTarget = outside.resolve("not-created-yet");
        Path worldLink = container.resolve("therian");
        try {
            Files.createSymbolicLink(worldLink, missingTarget);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            org.junit.jupiter.api.Assumptions.abort(
                    "Symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.prepareWorldFolder(container, "therian"));
        assertTrue(Files.notExists(missingTarget, java.nio.file.LinkOption.NOFOLLOW_LINKS));
    }

    @Test
    void rejectsRegularFileAtWorldFolderPath() throws Exception {
        Path container = Files.createDirectory(directory.resolve("worlds"));
        Files.writeString(container.resolve("therian"), "not a directory");
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.prepareWorldFolder(container, "therian"));
    }

    @Test
    void rejectsSymlinkedAncestorBeforeParentTraversalNormalization() throws Exception {
        Path realParent = Files.createDirectory(directory.resolve("real-parent"));
        Path nested = Files.createDirectory(realParent.resolve("nested"));
        Path linkedParent = directory.resolve("linked-parent");
        try {
            Files.createSymbolicLink(linkedParent, nested);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            org.junit.jupiter.api.Assumptions.abort(
                    "Symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        Path deceptiveContainer = linkedParent.resolve("..").resolve("worlds");
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(deceptiveContainer, "therian"));
        assertTrue(Files.notExists(realParent.resolve("worlds")));
        assertTrue(Files.notExists(directory.resolve("worlds")));
    }

    @Test
    void resolvesWorldAsDirectChildOfContainer() throws Exception {
        Path container = directory.resolve("worlds");

        assertEquals(container.resolve("therian").toAbsolutePath().normalize(),
                TherianWorldGenPlugin.resolveWorldFolder(container, "therian"));
    }

    @Test
    void rejectsTraversalAndNestedWorldNames() {
        Path container = directory.resolve("worlds");

        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, "../outside"));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, "nested/therian"));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, "nested/../therian"));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, "."));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, ".."));
    }

    @Test
    void rejectsAbsoluteAndBlankWorldNames() {
        Path container = directory.resolve("worlds");

        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, directory.resolve("external").toString()));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, "  "));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, ""));
    }

    @Test
    void rejectsMissingContainerOrWorldName() {
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(null, "therian"));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(directory, null));
    }
}
