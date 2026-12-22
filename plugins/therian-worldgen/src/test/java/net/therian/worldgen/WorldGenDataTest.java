package net.therian.worldgen;

import org.junit.jupiter.api.Test;
import org.bukkit.HeightMap;
import org.junit.jupiter.api.io.TempDir;

import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;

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
    void rejectsInvalidSignature() throws IOException {
        assertThrows(IOException.class, () -> WorldGenData.load(writeBundle(false, true)));
    }

    @Test
    void rejectsTruncatedBundle() throws IOException {
        assertThrows(IOException.class, () -> WorldGenData.load(writeBundle(true, false)));
    }

    @Test
    void verifiesDigestFromTheOpenedBundle() throws Exception {
        Path bundle = writeBundle(true, true);
        byte[] expected = MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(bundle));

        WorldGenData.load(bundle, expected);

        byte[] wrongDigest = expected.clone();
        wrongDigest[0] ^= 1;
        assertThrows(IOException.class, () -> WorldGenData.load(bundle, wrongDigest));
    }

    @Test
    void rejectsSameSizeBundleMutationAfterExpectedDigestWasCaptured() throws Exception {
        Path bundle = writeBundle(true, true);
        byte[] expected = MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(bundle));

        byte[] changed = Files.readAllBytes(bundle);
        changed[44 + 7] = 1; // Reserved byte: preserves the file size and cell semantics.
        Files.write(bundle, changed);

        assertThrows(IOException.class, () -> WorldGenData.load(bundle, expected));
    }

    @Test
    void rejectsDigestWithWrongLength() throws IOException {
        Path bundle = writeBundle(true, true);
        assertThrows(IOException.class, () -> WorldGenData.load(bundle, new byte[31]));
    }

    @Test
    void rejectsVerticalRangeWhoseSubtractionWouldOverflow() throws IOException {
        Path bundle = writeBundle(true, true);
        byte[] bytes = Files.readAllBytes(bundle);
        ByteBuffer header = ByteBuffer.wrap(bytes).order(ByteOrder.BIG_ENDIAN);
        header.putInt(16, 0);
        header.putInt(20, Integer.MIN_VALUE);
        header.putInt(24, Integer.MAX_VALUE);
        Files.write(bundle, bytes);

        assertThrows(IOException.class, () -> WorldGenData.load(bundle));
    }

    @Test
    void rejectsRasterCoordinatesThatOverflowWorldBlockCoordinates() throws IOException {
        Path bundle = writeBundle(true, true);
        byte[] bytes = Files.readAllBytes(bundle);
        ByteBuffer header = ByteBuffer.wrap(bytes).order(ByteOrder.BIG_ENDIAN);
        header.putInt(28, Integer.MAX_VALUE - 3);
        Files.write(bundle, bytes);

        assertThrows(IOException.class, () -> WorldGenData.load(bundle));
    }

    @Test
    void handlesQueriesOutsideRasterWithoutIntegerSubtractionOverflow() throws IOException {
        Path bundle = writeBundle(true, true);
        byte[] bytes = Files.readAllBytes(bundle);
        ByteBuffer header = ByteBuffer.wrap(bytes).order(ByteOrder.BIG_ENDIAN);
        header.putInt(28, Integer.MAX_VALUE - 15);
        Files.write(bundle, bytes);

        WorldGenData data = WorldGenData.load(bundle);
        assertFalse(data.inside(Integer.MIN_VALUE, 5));
        assertEquals(data.groundAt(Integer.MAX_VALUE - 15, 5),
                data.groundAt(Integer.MIN_VALUE, 5));
    }

    @Test
    void queriesOutsideEveryRasterEdgeContinueTheOceanWithoutChangingTheBorderFloor() throws IOException {
        WorldGenData data = WorldGenData.load(writeBundle(true, true));

        int[][] outside = {
                {-1, 5}, {16, 5}, {5, -1}, {5, 16},
                {-1, -1}, {16, 16}, {-1, 16}, {16, -1}
        };
        int[][] border = {
                {0, 5}, {15, 5}, {5, 0}, {5, 15},
                {0, 0}, {15, 15}, {0, 15}, {15, 0}
        };

        for (int i = 0; i < outside.length; i++) {
            int x = outside[i][0];
            int z = outside[i][1];
            assertFalse(data.inside(x, z));
            assertEquals(data.groundAt(border[i][0], border[i][1]), data.groundAt(x, z));
            assertEquals(WorldGenData.FLAG_WATER, data.flagsAt(x, z));
            assertEquals(0, data.waterAt(x, z));
            assertEquals(0, data.biomeAt(x, z));
            assertEquals(0, data.treeSpeciesAt(x, z));
        }
    }

    @Test
    void baseHeightHonorsHeightMapAndReturnsHighestBlockY() throws IOException {
        WorldGenData data = WorldGenData.load(writeBundle(true, true));

        assertEquals(52, TherianChunkGenerator.baseHeightAt(data, 0, 5, HeightMap.OCEAN_FLOOR_WG));
        assertEquals(63, TherianChunkGenerator.baseHeightAt(data, 0, 5, HeightMap.WORLD_SURFACE_WG));
        assertEquals(63, TherianChunkGenerator.baseHeightAt(data, 0, 5, HeightMap.MOTION_BLOCKING));
        assertEquals(82, TherianChunkGenerator.baseHeightAt(data, 5, 5, HeightMap.WORLD_SURFACE_WG));
        assertEquals(82, TherianChunkGenerator.baseHeightAt(data, 5, 5, HeightMap.OCEAN_FLOOR_WG));
    }

    @Test
    void rejectsOceanCellWithLandBiomeCode() throws IOException {
        Path bundle = writeBundle(true, true);
        byte[] bytes = Files.readAllBytes(bundle);
        int oceanIndex = 1;
        bytes[44 + oceanIndex * 8 + 4] = 1;
        Files.write(bundle, bytes);

        assertThrows(IOException.class, () -> WorldGenData.load(bundle));
    }

    @Test
    void rejectsOceanBorderCellsWithoutWaterClassification() throws IOException {
        Path bundle = writeBundle(true, true);
        byte[] bytes = Files.readAllBytes(bundle);
        bytes[44 + 5] = 0;
        Files.write(bundle, bytes);

        assertThrows(IOException.class, () -> WorldGenData.load(bundle));
    }

    @Test
    void rejectsCellsWithoutLandOrWaterClassification() throws IOException {
        Path bundle = writeBundle(true, true);
        byte[] bytes = Files.readAllBytes(bundle);
        int index = 5 * 16 + 5;
        bytes[44 + index * 8 + 5] = 0;
        Files.write(bundle, bytes);

        assertThrows(IOException.class, () -> WorldGenData.load(bundle));
    }

    @Test
    void rejectsTreeSpeciesWithoutTreeCandidateFlag() throws IOException {
        Path bundle = writeBundle(true, true);
        byte[] bytes = Files.readAllBytes(bundle);
        int dryLandIndex = 5 * 16 + 5;
        bytes[44 + dryLandIndex * 8 + 6] = 1;
        Files.write(bundle, bytes);

        assertThrows(IOException.class, () -> WorldGenData.load(bundle));
    }

    @Test
    void rejectsTreeCandidateWithoutTreeSpecies() throws IOException {
        Path bundle = writeBundle(true, true);
        byte[] bytes = Files.readAllBytes(bundle);
        int dryLandIndex = 5 * 16 + 5;
        bytes[44 + dryLandIndex * 8 + 5] = (byte) (WorldGenData.FLAG_LAND | WorldGenData.FLAG_TREE);
        Files.write(bundle, bytes);

        assertThrows(IOException.class, () -> WorldGenData.load(bundle));
    }

    @Test
    void rejectsTreeCandidateOutsideDryLand() throws IOException {
        Path bundle = writeBundle(true, true);
        byte[] bytes = Files.readAllBytes(bundle);
        int oceanIndex = 1;
        bytes[44 + oceanIndex * 8 + 5] = (byte) (WorldGenData.FLAG_WATER | WorldGenData.FLAG_TREE);
        bytes[44 + oceanIndex * 8 + 6] = 1;
        Files.write(bundle, bytes);

        assertThrows(IOException.class, () -> WorldGenData.load(bundle));
    }

    @Test
    void rejectsCellMarkedAsBothRiverAndLake() throws IOException {
        Path bundle = writeBundle(true, true);
        byte[] bytes = Files.readAllBytes(bundle);
        int index = 5 * 16 + 5;
        ByteBuffer cell = ByteBuffer.wrap(bytes).order(ByteOrder.BIG_ENDIAN);
        cell.putShort(44 + index * 8 + 2, (short) 0);
        bytes[44 + index * 8 + 5] = (byte) (WorldGenData.FLAG_LAND | WorldGenData.FLAG_WATER
                | WorldGenData.FLAG_RIVER | WorldGenData.FLAG_LAKE);
        Files.write(bundle, bytes);

        assertThrows(IOException.class, () -> WorldGenData.load(bundle));
    }

    @Test
    void rejectsBundleInsideSymlinkedParentDirectory() throws IOException {
        Path original = writeBundle(true, true);
        Path realParent = Files.createDirectory(directory.resolve("real-bundle-parent"));
        Path realBundle = realParent.resolve("terrain.bundle");
        Files.move(original, realBundle);
        Path linkedParent = directory.resolve("linked-bundle-parent");
        try {
            Files.createSymbolicLink(linkedParent, realParent);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            org.junit.jupiter.api.Assumptions.abort(
                    "Directory symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertThrows(IOException.class,
                () -> WorldGenData.load(linkedParent.resolve("terrain.bundle")));
    }
}
