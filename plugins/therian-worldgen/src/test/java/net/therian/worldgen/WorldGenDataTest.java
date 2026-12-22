package net.therian.worldgen;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HexFormat;

import static org.junit.jupiter.api.Assertions.*;
import static org.junit.jupiter.api.Assumptions.abort;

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
                    boolean tree = x == 8 && z == 8;
                    out.writeByte(ocean ? 0 : 1);
                    out.writeByte(ocean ? WorldGenData.FLAG_WATER
                            : WorldGenData.FLAG_LAND | (tree ? WorldGenData.FLAG_TREE : 0));
                    out.writeByte(tree ? 1 : 0); out.writeByte(0);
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
    void selectsTreeCandidateSafelyInsideChunkBounds() throws IOException {
        WorldGenData data = WorldGenData.load(writeBundle(true, true));
        assertTrue(data.treeSample() >= 0);
        int x = data.sampleX(data.treeSample());
        int z = data.sampleZ(data.treeSample());
        assertEquals(8, x);
        assertEquals(8, z);
        assertEquals(1, data.treeSpeciesAt(x, z));
    }

    @Test
    void selectsTreeCandidateUsingNegativeWorldCoordinates() throws IOException {
        Path file = writeBundle(true, true);
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(28L);
            random.writeInt(-6);
            random.seek(32L);
            random.writeInt(-6);
        }

        WorldGenData data = WorldGenData.load(file);
        assertEquals(2, data.sampleX(data.treeSample()));
        assertEquals(2, data.sampleZ(data.treeSample()));
    }

    @Test
    void rejectsTreeCandidateWhoseCanopyWouldCrossChunkBoundary() throws IOException {
        Path file = writeBundle(true, true);
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(28L);
            random.writeInt(8);
            random.seek(32L);
            random.writeInt(8);
        }

        WorldGenData data = WorldGenData.load(file);
        assertEquals(-1, data.treeSample());
    }

    @Test
    void acceptsSpawnWithExactlyTwoClearBlocksAtWorldCeiling() throws IOException {
        Path file = writeBundle(true, true);
        long spawnCellOffset = 44L + (5L * 16L + 5L) * 8L;
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(spawnCellOffset);
            random.writeShort(254); // sea level 63 + ground offset 254 = Y 317; Y 318 and 319 remain inside the world.
        }
        assertEquals(317, WorldGenData.load(file).spawnGroundY());
    }

    @Test
    void rejectsSpawnWithoutTwoBlockPlayerClearance() throws IOException {
        Path file = writeBundle(true, true);
        long spawnCellOffset = 44L + (5L * 16L + 5L) * 8L;
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(spawnCellOffset);
            random.writeShort(255); // ground Y=318; the second clear block would be at maxY=320.
        }
        assertThrows(IOException.class, () -> WorldGenData.load(file));
    }

    @Test
    void rejectsOceanBiomeCodeOnLandCell() throws IOException {
        Path file = writeBundle(true, true);
        long biomeOffset = 44L + (5L * 16L + 5L) * 8L + 4L;
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(biomeOffset);
            random.writeByte(0);
        }
        assertThrows(IOException.class, () -> WorldGenData.load(file));
    }

    @Test
    void rejectsLandBiomeCodeOnOceanCell() throws IOException {
        Path file = writeBundle(true, true);
        long biomeOffset = 44L + (5L * 16L) * 8L + 4L;
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(biomeOffset);
            random.writeByte(1);
        }
        assertThrows(IOException.class, () -> WorldGenData.load(file));
    }

    @Test
    void outsideRasterCoordinatesUseOceanFlagsAndClampedEdgeBed() throws IOException {
        WorldGenData data = WorldGenData.load(writeBundle(true, true));

        int[][] outside = {
                {-1, 5}, {16, 5}, {5, -1}, {5, 16},
        };
        for (int[] point : outside) {
            int x = point[0];
            int z = point[1];
            assertEquals(WorldGenData.FLAG_WATER, data.flagsAt(x, z));
            assertEquals(0, data.waterAt(x, z));
            assertEquals(0, data.biomeAt(x, z));
            assertEquals(0, data.treeSpeciesAt(x, z));
            assertEquals(-10, data.groundAt(x, z));
        }
    }


    @Test
    void rejectsSymbolicLinkBundlePath() throws IOException {
        Path bundle = writeBundle(true, true);
        Path link = directory.resolve("linked-terrain.bundle");
        try {
            Files.createSymbolicLink(link, bundle);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            abort("Symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertTrue(Files.isSymbolicLink(link));
        assertThrows(IOException.class, () -> WorldGenData.load(link));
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
            abort("Directory symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertThrows(IOException.class,
                () -> WorldGenData.load(linkedParent.resolve("terrain.bundle")));
    }

    @Test
    void rejectsInvalidSignature() throws IOException {
        assertThrows(IOException.class, () -> WorldGenData.load(writeBundle(false, true)));
    }

    @Test
    void rejectsFreshwaterFeatureWithoutWaterSurface() throws IOException {
        Path file = writeBundle(true, true);
        long flagsOffset = 44L + (5L * 16L + 5L) * 8L + 5L;
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(flagsOffset);
            random.writeByte(WorldGenData.FLAG_LAND | WorldGenData.FLAG_RIVER);
        }
        assertThrows(IOException.class, () -> WorldGenData.load(file));
    }

    @Test
    void rejectsTreeSpeciesCodeWithoutTreeFlag() throws IOException {
        Path file = writeBundle(true, true);
        long speciesOffset = 44L + (5L * 16L + 5L) * 8L + 6L;
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(speciesOffset);
            random.writeByte(1);
        }

        IOException error = assertThrows(IOException.class, () -> WorldGenData.load(file));
        assertTrue(error.getMessage().contains("requires the tree flag"));
    }

    @Test
    void rejectsWaterOverLandWithoutRiverOrLakeClassification() throws IOException {
        Path file = writeBundle(true, true);
        long cellOffset = 44L + (5L * 16L + 5L) * 8L;
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(cellOffset + 2L);
            random.writeShort(25);
            random.seek(cellOffset + 5L);
            random.writeByte(WorldGenData.FLAG_LAND | WorldGenData.FLAG_WATER);
        }
        assertThrows(IOException.class, () -> WorldGenData.load(file));
    }

    @Test
    void rejectsCoordinateRangeOverflow() throws IOException {
        Path file = writeBundle(true, true);
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(28L);
            random.writeInt(Integer.MAX_VALUE - 5);
        }
        assertThrows(IOException.class, () -> WorldGenData.load(file));
    }

    @Test
    void rejectsVerticalRangeTooShortForBedrockAndWaterClearance() throws IOException {
        Path file = writeBundle(true, true);
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(16L);
            random.writeInt(-62);
            random.seek(24L);
            random.writeInt(-57);
        }

        IOException error = assertThrows(IOException.class, () -> WorldGenData.load(file));
        assertTrue(error.getMessage().contains("at least eight blocks"));
    }

    @Test
    void rejectsTerrainSurfaceInsideBedrockFoundationBand() throws IOException {
        Path file = writeBundle(true, true);
        long cellOffset = 44L + (5L * 16L + 5L) * 8L;
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(cellOffset);
            random.writeShort(-126); // Sea level 63 + offset -126 = Y -63, inside the bedrock band.
        }

        IOException error = assertThrows(IOException.class, () -> WorldGenData.load(file));
        assertTrue(error.getMessage().contains("five-block bedrock foundation"));
    }

    @Test
    void rejectsOverflowingVerticalRange() throws IOException {
        Path file = writeBundle(true, true);
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(20L);
            random.writeInt(Integer.MIN_VALUE);
            random.seek(24L);
            random.writeInt(Integer.MAX_VALUE);
        }
        assertThrows(IOException.class, () -> WorldGenData.load(file));
    }

    @Test
    void rejectsTruncatedBundle() throws IOException {
        assertThrows(IOException.class, () -> WorldGenData.load(writeBundle(true, false)));
    }

    @Test
    void rejectsBundleWithUnexpectedTrailingBytes() throws IOException {
        Path file = writeBundle(true, true);
        Files.write(file, new byte[] {0}, java.nio.file.StandardOpenOption.APPEND);
        IOException error = assertThrows(IOException.class, () -> WorldGenData.load(file));
        assertTrue(error.getMessage().contains("size does not match"));
    }

    @Test
    void loadsBundleWithMatchingSidecarDigestOnTheParsingStream() throws Exception {
        Path file = writeBundle(true, true);
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(file));
        Path checksum = file.resolveSibling(file.getFileName() + ".sha256");
        Files.writeString(checksum,
                HexFormat.of().formatHex(digest) + "  " + file.getFileName() + "\n",
                StandardCharsets.US_ASCII);

        byte[] expected = TerrainBundleIntegrity.readExpectedDigest(file);
        WorldGenData data = WorldGenData.load(file, expected);
        assertEquals(83, data.spawnGroundY());
    }

    @Test
    void rejectsBundleChangedAfterSidecarDigestWasRead() throws Exception {
        Path file = writeBundle(true, true);
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(file));
        Path checksum = file.resolveSibling(file.getFileName() + ".sha256");
        Files.writeString(checksum,
                HexFormat.of().formatHex(digest) + "  " + file.getFileName() + "\n",
                StandardCharsets.US_ASCII);

        byte[] expected = TerrainBundleIntegrity.readExpectedDigest(file);
        try (var random = new java.io.RandomAccessFile(file.toFile(), "rw")) {
            random.seek(44L + 7L);
            random.writeByte(1); // Change a reserved byte without changing the file length.
        }

        IOException error = assertThrows(IOException.class, () -> WorldGenData.load(file, expected));
        assertTrue(error.getMessage().contains("SHA-256 does not match"));
    }

    @Test
    void rejectsExpectedDigestWithWrongLength() throws IOException {
        assertThrows(IOException.class, () -> WorldGenData.load(writeBundle(true, true), new byte[31]));
    }
}
