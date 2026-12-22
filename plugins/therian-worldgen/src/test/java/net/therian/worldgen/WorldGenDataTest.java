package net.therian.worldgen;

import org.bukkit.HeightMap;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.*;

class WorldGenDataTest {
    @TempDir Path directory;

    private void writeValidCells(DataOutputStream out) throws IOException {
        for (int i = 0; i < 256; i++) {
            int x = i % 16;
            int z = i / 16;
            boolean ocean = x == 0 || x == 15 || z == 0 || z == 15;
            out.writeShort(ocean ? -10 : 20);
            out.writeShort(ocean ? 0 : Short.MIN_VALUE);
            out.writeByte(ocean ? 0 : 1);
            out.writeByte(ocean ? WorldGenData.FLAG_WATER : WorldGenData.FLAG_LAND);
            out.writeByte(0); out.writeByte(0);
        }
    }

    private Path writeBundle(boolean validMagic, boolean complete) throws IOException {
        Path file = directory.resolve("terrain.bundle");
        try (DataOutputStream out = new DataOutputStream(Files.newOutputStream(file))) {
            out.write((validMagic ? "THERIAN1" : "BROKEN!!").getBytes(java.nio.charset.StandardCharsets.US_ASCII));
            out.writeInt(16); out.writeInt(16);
            out.writeInt(63); out.writeInt(-64); out.writeInt(320);
            out.writeInt(0); out.writeInt(0); out.writeInt(5); out.writeInt(5);
            if (complete) writeValidCells(out);
        }
        return file;
    }

    @Test
    void readsValidBundleAndSpawn() throws IOException {
        WorldGenData data = WorldGenData.load(writeBundle(true, true));
        assertEquals(16, data.width());
        assertEquals(16, data.height());
        assertEquals(5, data.worldSpawnX());
        assertEquals(5, data.worldSpawnZ());
        assertEquals(83, data.spawnGroundY());
    }

    @Test
    void rejectsWorldCoordinateOverflow() throws IOException {
        Path file = directory.resolve("overflow.bundle");
        try (DataOutputStream out = new DataOutputStream(Files.newOutputStream(file))) {
            out.write("THERIAN1".getBytes(java.nio.charset.StandardCharsets.US_ASCII));
            out.writeInt(16); out.writeInt(16);
            out.writeInt(63); out.writeInt(-64); out.writeInt(320);
            out.writeInt(Integer.MAX_VALUE - 5); out.writeInt(0);
            out.writeInt(5); out.writeInt(5);
            writeValidCells(out);
        }
        assertThrows(IOException.class, () -> WorldGenData.load(file));
    }

    @Test
    void rejectsVerticalRangeThatOverflowsIntSubtraction() throws IOException {
        Path file = directory.resolve("vertical-overflow.bundle");
        try (DataOutputStream out = new DataOutputStream(Files.newOutputStream(file))) {
            out.write("THERIAN1".getBytes(java.nio.charset.StandardCharsets.US_ASCII));
            out.writeInt(16); out.writeInt(16);
            out.writeInt(0); out.writeInt(Integer.MIN_VALUE); out.writeInt(Integer.MAX_VALUE);
            out.writeInt(0); out.writeInt(0); out.writeInt(5); out.writeInt(5);
            writeValidCells(out);
        }
        assertThrows(IOException.class, () -> WorldGenData.load(file));
    }

    @Test
    void clampsOutOfRangeGroundCoordinatesWithoutIntegerOverflow() throws IOException {
        Path file = directory.resolve("offset-edge.bundle");
        try (DataOutputStream out = new DataOutputStream(Files.newOutputStream(file))) {
            out.write("THERIAN1".getBytes(java.nio.charset.StandardCharsets.US_ASCII));
            out.writeInt(16); out.writeInt(16);
            out.writeInt(63); out.writeInt(-64); out.writeInt(320);
            out.writeInt(100); out.writeInt(100); out.writeInt(5); out.writeInt(5);
            for (int i = 0; i < 256; i++) {
                int x = i % 16;
                int z = i / 16;
                boolean ocean = x == 0 || x == 15 || z == 0 || z == 15;
                int ground = ocean ? (x == 15 ? -20 : -10) : 20;
                out.writeShort(ground);
                out.writeShort(ocean ? 0 : Short.MIN_VALUE);
                out.writeByte(ocean ? 0 : 1);
                out.writeByte(ocean ? WorldGenData.FLAG_WATER : WorldGenData.FLAG_LAND);
                out.writeByte(0); out.writeByte(0);
            }
        }

        WorldGenData data = WorldGenData.load(file);
        assertEquals(-10, data.groundAt(Integer.MIN_VALUE, 108));
        assertEquals(-20, data.groundAt(Integer.MAX_VALUE, 108));
    }

    @Test
    void treeFootprintMustStayInsideChunkForTwoBlockCanopy() {
        assertTrue(TherianChunkGenerator.isTreeFootprintInsideChunk(2, 2));
        assertTrue(TherianChunkGenerator.isTreeFootprintInsideChunk(13, 13));
        assertTrue(TherianChunkGenerator.isTreeFootprintInsideChunk(8, 8));
        assertFalse(TherianChunkGenerator.isTreeFootprintInsideChunk(1, 8));
        assertFalse(TherianChunkGenerator.isTreeFootprintInsideChunk(14, 8));
        assertFalse(TherianChunkGenerator.isTreeFootprintInsideChunk(8, 1));
        assertFalse(TherianChunkGenerator.isTreeFootprintInsideChunk(8, 14));
    }

    @Test
    void baseHeightUsesRequestedHeightMapForLandAndWater() {
        int seaLevel = 63;
        int groundOffset = 20;
        int waterOffset = 0;
        int landFlags = WorldGenData.FLAG_LAND;
        int waterFlags = WorldGenData.FLAG_WATER;

        int solidTop = seaLevel + groundOffset - 1;
        int waterTop = seaLevel + waterOffset;

        for (HeightMap map : HeightMap.values()) {
            assertEquals(solidTop, TherianChunkGenerator.baseHeight(
                    seaLevel, groundOffset, waterOffset, landFlags, map));
        }
        for (HeightMap map : new HeightMap[]{HeightMap.WORLD_SURFACE, HeightMap.WORLD_SURFACE_WG,
                HeightMap.MOTION_BLOCKING, HeightMap.MOTION_BLOCKING_NO_LEAVES}) {
            assertEquals(waterTop, TherianChunkGenerator.baseHeight(
                    seaLevel, groundOffset, waterOffset, waterFlags, map));
        }
        assertEquals(solidTop, TherianChunkGenerator.baseHeight(
                seaLevel, groundOffset, waterOffset, waterFlags, HeightMap.OCEAN_FLOOR));
        assertEquals(solidTop, TherianChunkGenerator.baseHeight(
                seaLevel, groundOffset, waterOffset, waterFlags, HeightMap.OCEAN_FLOOR_WG));
    }

    @Test
    void rejectsInvalidSignature() throws IOException {
        assertThrows(IOException.class, () -> WorldGenData.load(writeBundle(false, true)));
    }

    @Test
    void rejectsTruncatedBundle() throws IOException {
        assertThrows(IOException.class, () -> WorldGenData.load(writeBundle(true, false)));
    }
}
