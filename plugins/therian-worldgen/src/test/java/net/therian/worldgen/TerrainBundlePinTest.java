package net.therian.worldgen;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class TerrainBundlePinTest {
    @TempDir
    Path directory;

    @Test
    void createsWorldPinAndAcceptsSameBundleAfterRestart() throws Exception {
        byte[] digest = digest("bundle-v1");

        TerrainBundlePin.verifyOrCreate(directory, digest);
        TerrainBundlePin.verifyOrCreate(directory, digest);

        Path pin = directory.resolve("therian-worldgen.bundle.sha256");
        assertTrue(Files.isRegularFile(pin));
        assertEquals(java.util.HexFormat.of().formatHex(digest) + "\n",
                Files.readString(pin, StandardCharsets.US_ASCII));
    }

    @Test
    void rejectsChangedBundleForAnExistingWorld() throws Exception {
        TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1"));

        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v2")));
    }

    @Test
    void allowsPinningAnUninitializedWorldWithAnEmptyRegionDirectory() throws Exception {
        Files.createDirectory(directory.resolve("region"));

        TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1"));

        assertTrue(Files.isRegularFile(directory.resolve("therian-worldgen.bundle.sha256")));
    }

    @Test
    void rejectsLegacyWorldWithRegionDataAndNoBundlePin() throws Exception {
        Path region = Files.createDirectory(directory.resolve("region"));
        Files.writeString(region.resolve("r.0.0.mca"), "existing chunk data", StandardCharsets.UTF_8);

        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v2")));
        assertTrue(Files.exists(region.resolve("r.0.0.mca")));
        assertTrue(Files.notExists(directory.resolve("therian-worldgen.bundle.sha256")));
    }

    @Test
    void rejectsSymbolicLinkRegionDirectoryForUnpinnedWorld() throws Exception {
        Path outside = Files.createDirectory(directory.resolve("outside"));
        Path regionLink = directory.resolve("region");
        try {
            Files.createSymbolicLink(regionLink, outside);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            org.junit.jupiter.api.Assumptions.abort(
                    "Symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1")));
    }

    @Test
    void acceptsRestoredWorldWhenCopiedPinMatchesTheBundle() throws Exception {
        byte[] digest = digest("bundle-v1");
        TerrainBundlePin.verifyOrCreate(directory, digest);
        Path sourceRegion = Files.createDirectory(directory.resolve("region"));
        Files.writeString(sourceRegion.resolve("r.0.0.mca"), "region snapshot", StandardCharsets.UTF_8);

        Path restored = Files.createDirectory(directory.resolve("restored"));
        Files.copy(directory.resolve("therian-worldgen.bundle.sha256"),
                restored.resolve("therian-worldgen.bundle.sha256"));
        Path restoredRegion = Files.createDirectory(restored.resolve("region"));
        Files.copy(sourceRegion.resolve("r.0.0.mca"), restoredRegion.resolve("r.0.0.mca"));

        TerrainBundlePin.verifyOrCreate(restored, digest);
        assertTrue(Files.isRegularFile(restored.resolve("therian-worldgen.bundle.sha256")));
        assertTrue(Files.isRegularFile(restoredRegion.resolve("r.0.0.mca")));
    }

    @Test
    void rejectsRestoredWorldWhenCopiedPinDoesNotMatchTheBundle() throws Exception {
        TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1"));
        Path restored = Files.createDirectory(directory.resolve("restored"));
        Files.copy(directory.resolve("therian-worldgen.bundle.sha256"),
                restored.resolve("therian-worldgen.bundle.sha256"));
        Files.createDirectory(restored.resolve("region"));

        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(restored, digest("bundle-v2")));
    }

    @Test
    void concurrentPinCreationNeverOverwritesTheWinningDigest() throws Exception {
        byte[] firstDigest = digest("bundle-v1");
        byte[] secondDigest = digest("bundle-v2");
        CountDownLatch start = new CountDownLatch(1);
        ExecutorService workers = Executors.newFixedThreadPool(2);
        try {
            Future<Boolean> first = workers.submit(() -> {
                start.await();
                try {
                    TerrainBundlePin.verifyOrCreate(directory, firstDigest);
                    return true;
                } catch (IOException exception) {
                    return false;
                }
            });
            Future<Boolean> second = workers.submit(() -> {
                start.await();
                try {
                    TerrainBundlePin.verifyOrCreate(directory, secondDigest);
                    return true;
                } catch (IOException exception) {
                    return false;
                }
            });

            start.countDown();
            assertTrue(first.get() ^ second.get(),
                    "exactly one competing bundle digest may create the world pin");
            Path pin = directory.resolve("therian-worldgen.bundle.sha256");
            String actual = Files.readString(pin, StandardCharsets.US_ASCII);
            assertTrue(actual.equals(java.util.HexFormat.of().formatHex(firstDigest) + "\n")
                    || actual.equals(java.util.HexFormat.of().formatHex(secondDigest) + "\n"));
            try (var entries = Files.newDirectoryStream(directory, ".therian-worldgen.bundle.sha256.*.tmp")) {
                assertTrue(!entries.iterator().hasNext(), "temporary pin files must be cleaned up");
            }
        } finally {
            workers.shutdownNow();
        }
    }

    @Test
    void rejectsSymbolicLinkWorldFolder() throws Exception {
        Path target = Files.createDirectory(directory.resolve("real-world"));
        Path link = directory.resolve("linked-world");
        try {
            Files.createSymbolicLink(link, target);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            org.junit.jupiter.api.Assumptions.abort(
                    "Symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(link, digest("bundle-v1")));
        assertTrue(Files.notExists(target.resolve("therian-worldgen.bundle.sha256")));
    }

    @Test
    void rejectsSymbolicLinkPinForExistingWorld() throws Exception {
        Path target = directory.resolve("external-pin.txt");
        Files.writeString(target, java.util.HexFormat.of().formatHex(digest("bundle-v1")) + "\n",
                StandardCharsets.US_ASCII);
        Path pin = directory.resolve("therian-worldgen.bundle.sha256");
        try {
            Files.createSymbolicLink(pin, target);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            org.junit.jupiter.api.Assumptions.abort(
                    "Symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1")));
    }

    @Test
    void rejectsRegionSymlinkEvenWhenWorldAlreadyHasMatchingPin() throws Exception {
        TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1"));
        Path region = Files.createDirectory(directory.resolve("region"));
        Path outside = Files.createDirectory(directory.resolve("outside"));
        Files.delete(region);
        try {
            Files.createSymbolicLink(region, outside);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            org.junit.jupiter.api.Assumptions.abort(
                    "Symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1")));
    }

    @Test
    void rejectsNonDirectoryRegionPathEvenWhenWorldIsPinned() throws Exception {
        TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1"));
        Files.writeString(directory.resolve("region"), "not a directory", StandardCharsets.UTF_8);

        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1")));
    }

    @Test
    void rejectsMalformedDigestAndUnsafePinFile() throws Exception {
        assertThrows(IOException.class, () -> TerrainBundlePin.verifyOrCreate(directory, new byte[31]));

        Path pin = directory.resolve("therian-worldgen.bundle.sha256");
        Files.writeString(pin, "invalid", StandardCharsets.US_ASCII);
        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1")));
    }

    private static byte[] digest(String value) throws Exception {
        return MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8));
    }
}
