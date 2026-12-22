package net.therian.worldgen;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.*;

class WorldGenDataTest {
    @TempDir Path directory;

    private Path writeBundle(boolean validMagic, boolean complete) throws IOException {
        Path file = directory.resolve("terrain.bundle");
        try (DataOutputStream out = new DataOutputStream(Files.newOutputStream(file))) {
            out.write((validMagic ? "THERIAN1" : "BROKEN!!").getBytes(java.nio.charset.StandardCharsets.US_ASCII));
            out.writeInt(16); out.writeInt(16);
            out.writeInt(63); out.writeInt(-64); out.writeInt(320);
            out.writeInt(0); out.writeInt(0); out.writeInt(5); out.writeInt(5);
            if (complete) {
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
    void rejectsInvalidSignature() throws IOException {
        assertThrows(IOException.class, () -> WorldGenData.load(writeBundle(false, true)));
    }

    @Test
    void rejectsTruncatedBundle() throws IOException {
        assertThrows(IOException.class, () -> WorldGenData.load(writeBundle(true, false)));
    }
}
