package net.therian.worldgen;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.abort;

class TherianWorldGenPluginTest {
    @TempDir
    Path directory;

    @Test
    void acceptsOnlyTheSupportedGeneratorId() {
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId(null));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId(""));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId("   "));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId("continent-01"));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId("CONTINENT-01"));

        org.junit.jupiter.api.Assertions.assertFalse(TherianWorldGenPlugin.supportsGeneratorId("unknown"));
        org.junit.jupiter.api.Assertions.assertFalse(TherianWorldGenPlugin.supportsGeneratorId("../terrain.bundle"));
        org.junit.jupiter.api.Assertions.assertFalse(TherianWorldGenPlugin.supportsGeneratorId("continent-02"));
    }

    @Test
    void resolvesWorldFolderDirectlyUnderWorldContainer() throws Exception {
        Path container = Files.createDirectory(directory.resolve("worlds"));
        assertEquals(container.resolve("therian"),
                TerrainBundlePin.resolveWorldFolder(container, "therian"));
    }

    @Test
    void rejectsTraversalAbsoluteAndNestedWorldNames() throws Exception {
        Path container = Files.createDirectory(directory.resolve("worlds"));
        assertThrows(IOException.class,
                () -> TerrainBundlePin.resolveWorldFolder(container, "../outside"));
        assertThrows(IOException.class,
                () -> TerrainBundlePin.resolveWorldFolder(container, "nested/world"));
        assertThrows(IOException.class,
                () -> TerrainBundlePin.resolveWorldFolder(container, "nested\\world"));
        assertThrows(IOException.class,
                () -> TerrainBundlePin.resolveWorldFolder(container, container.resolve("outside").toString()));
    }

    @Test
    void rejectsSymbolicLinkWorldContainerBeforeNormalization() throws Exception {
        Path realContainer = Files.createDirectory(directory.resolve("real-worlds"));
        Path linkedContainer = directory.resolve("linked-worlds");
        try {
            Files.createSymbolicLink(linkedContainer, realContainer);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            abort("Directory symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertThrows(IOException.class,
                () -> TerrainBundlePin.resolveWorldFolder(linkedContainer, "therian"));
    }

    @Test
    void rejectsWorldFolderThatIsASymbolicLink() throws Exception {
        Path container = Files.createDirectory(directory.resolve("worlds"));
        Path target = Files.createDirectory(directory.resolve("target-world"));
        Path link = container.resolve("therian");
        try {
            Files.createSymbolicLink(link, target);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            abort("Symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertThrows(IOException.class,
                () -> TerrainBundlePin.resolveWorldFolder(container, "therian"));
    }
    @Test
    void requiresTwoAirBlocksAboveSpawnGround() {
        assertTrue(TherianWorldGenPlugin.hasSpawnClearance(
                org.bukkit.Material.AIR, org.bukkit.Material.AIR));
        assertTrue(TherianWorldGenPlugin.hasSpawnClearance(
                org.bukkit.Material.CAVE_AIR, org.bukkit.Material.VOID_AIR));
        org.junit.jupiter.api.Assertions.assertFalse(TherianWorldGenPlugin.hasSpawnClearance(
                org.bukkit.Material.STONE, org.bukkit.Material.AIR));
        org.junit.jupiter.api.Assertions.assertFalse(TherianWorldGenPlugin.hasSpawnClearance(
                org.bukkit.Material.AIR, org.bukkit.Material.OAK_LEAVES));
    }

}
