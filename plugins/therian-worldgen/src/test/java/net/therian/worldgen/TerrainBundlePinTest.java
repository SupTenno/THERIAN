package net.therian.worldgen;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.BasicFileAttributes;
import java.nio.file.attribute.FileTime;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.stream.Stream;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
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
    void concurrentFirstUsePublishesOneCompletePinForTheSameBundle() throws Exception {
        byte[] digest = digest("bundle-concurrent");
        int workers = 12;
        ExecutorService executor = Executors.newFixedThreadPool(workers);
        CountDownLatch ready = new CountDownLatch(workers);
        CountDownLatch start = new CountDownLatch(1);
        List<Future<?>> futures = new ArrayList<>();

        try {
            for (int index = 0; index < workers; index++) {
                futures.add(executor.submit(() -> {
                    ready.countDown();
                    if (!start.await(5, TimeUnit.SECONDS)) {
                        throw new IOException("timed out waiting for concurrent start");
                    }
                    TerrainBundlePin.verifyOrCreate(directory, digest);
                    return null;
                }));
            }
            assertTrue(ready.await(5, TimeUnit.SECONDS));
            start.countDown();
            for (Future<?> future : futures) {
                future.get(10, TimeUnit.SECONDS);
            }
        } finally {
            executor.shutdownNow();
            assertTrue(executor.awaitTermination(5, TimeUnit.SECONDS));
        }

        Path pin = directory.resolve("therian-worldgen.bundle.sha256");
        assertEquals(java.util.HexFormat.of().formatHex(digest) + "\n",
                Files.readString(pin, StandardCharsets.US_ASCII));
        try (Stream<Path> children = Files.list(directory)) {
            assertFalse(children.anyMatch(path -> path.getFileName().toString()
                    .startsWith(".therian-worldgen-pin-")));
        }
    }

    @Test
    void concurrentDifferentBundlesCannotReplaceTheFirstPublishedPin() throws Exception {
        byte[] firstDigest = digest("bundle-a");
        byte[] secondDigest = digest("bundle-b");
        int workers = 2;
        ExecutorService executor = Executors.newFixedThreadPool(workers);
        CountDownLatch ready = new CountDownLatch(workers);
        CountDownLatch start = new CountDownLatch(1);
        AtomicInteger accepted = new AtomicInteger();
        List<Future<?>> futures = new ArrayList<>();

        try {
            for (byte[] candidate : List.of(firstDigest, secondDigest)) {
                futures.add(executor.submit(() -> {
                    ready.countDown();
                    if (!start.await(5, TimeUnit.SECONDS)) {
                        throw new IOException("timed out waiting for concurrent start");
                    }
                    try {
                        TerrainBundlePin.verifyOrCreate(directory, candidate);
                        accepted.incrementAndGet();
                    } catch (IOException expectedForLosingDigest) {
                        // Exactly one distinct digest may claim a new world's pin.
                    }
                    return null;
                }));
            }
            assertTrue(ready.await(5, TimeUnit.SECONDS));
            start.countDown();
            for (Future<?> future : futures) {
                future.get(10, TimeUnit.SECONDS);
            }
        } finally {
            executor.shutdownNow();
            assertTrue(executor.awaitTermination(5, TimeUnit.SECONDS));
        }

        assertEquals(1, accepted.get());
        Path pin = directory.resolve("therian-worldgen.bundle.sha256");
        String stored = Files.readString(pin, StandardCharsets.US_ASCII);
        assertTrue(stored.equals(java.util.HexFormat.of().formatHex(firstDigest) + "\n")
                || stored.equals(java.util.HexFormat.of().formatHex(secondDigest) + "\n"));
    }

    @Test
    void recoversWhenPreviousStartupLeftAnUnpublishedTemporaryPin() throws Exception {
        Path abandoned = directory.resolve(".therian-worldgen-pin-interrupted.tmp");
        Files.writeString(abandoned, "partial pin");

        byte[] digest = digest("bundle-after-interruption");
        TerrainBundlePin.verifyOrCreate(directory, digest);
        TerrainBundlePin.verifyOrCreate(directory, digest);

        Path pin = directory.resolve("therian-worldgen.bundle.sha256");
        assertEquals(java.util.HexFormat.of().formatHex(digest) + "\n",
                Files.readString(pin, StandardCharsets.US_ASCII));
        assertTrue(Files.exists(abandoned));
    }

    @Test
    void acceptsPublishedPinWhenCrashLeftItsTemporaryHardLinkName() throws Exception {
        byte[] digest = digest("bundle-published-before-crash");
        Path pin = directory.resolve("therian-worldgen.bundle.sha256");
        Path temporary = directory.resolve(".therian-worldgen-pin-published.tmp");
        String contents = java.util.HexFormat.of().formatHex(digest) + "\n";
        Files.writeString(temporary, contents, StandardCharsets.US_ASCII);
        Files.createLink(pin, temporary);

        TerrainBundlePin.verifyOrCreate(directory, digest);
        assertEquals(contents, Files.readString(pin, StandardCharsets.US_ASCII));
        assertTrue(Files.exists(temporary));
        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(directory, digest("different-bundle")));
    }

    @Test
    void rejectsLegacyWorldWithExistingEntityOrPoiStorage() throws Exception {
        for (String directoryName : List.of("entities", "poi")) {
            Path world = Files.createDirectory(directory.resolve(directoryName + "-world"));
            Path storage = Files.createDirectory(world.resolve(directoryName));
            Files.writeString(storage.resolve("r.0.0.mca"), "existing data");

            assertThrows(IOException.class,
                    () -> TerrainBundlePin.verifyOrCreate(world, digest("bundle-v1")));
            assertFalse(Files.exists(world.resolve("therian-worldgen.bundle.sha256")));
        }
    }

    @Test
    void rejectsNonDirectoryEntityOrPoiPathEvenWhenWorldIsPinned() throws Exception {
        for (String directoryName : List.of("entities", "poi")) {
            Path world = Files.createDirectory(directory.resolve(directoryName + "-world"));
            TerrainBundlePin.verifyOrCreate(world, digest("bundle-v1"));
            Files.writeString(world.resolve(directoryName), "not a directory");

            assertThrows(IOException.class,
                    () -> TerrainBundlePin.verifyOrCreate(world, digest("bundle-v1")));
        }
    }

    @Test
    void rejectsSymlinkEntityOrPoiPathEvenWhenWorldIsPinned() throws Exception {
        Path outside = Files.createDirectory(directory.resolve("outside"));
        for (String directoryName : List.of("entities", "poi")) {
            Path world = Files.createDirectory(directory.resolve(directoryName + "-world"));
            TerrainBundlePin.verifyOrCreate(world, digest("bundle-v1"));
            try {
                Files.createSymbolicLink(world.resolve(directoryName), outside);
            } catch (UnsupportedOperationException | SecurityException | IOException exception) {
                org.junit.jupiter.api.Assumptions.abort(
                        "Symbolic links are unavailable in this test environment: " + exception.getMessage());
            }

            assertThrows(IOException.class,
                    () -> TerrainBundlePin.verifyOrCreate(world, digest("bundle-v1")));
        }
    }

    @Test
    void rejectsChangedBundleForAnExistingWorld() throws Exception {
        TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1"));

        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v2")));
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
    void rejectsMalformedDigestAndUnsafePinFile() throws Exception {
        assertThrows(IOException.class, () -> TerrainBundlePin.verifyOrCreate(directory, new byte[31]));

        Path pin = directory.resolve("therian-worldgen.bundle.sha256");
        Files.writeString(pin, "invalid", StandardCharsets.US_ASCII);
        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1")));
    }

    @Test
    void rejectsWorldFolderInsideSymlinkedParentDirectory() throws Exception {
        Path realParent = Files.createDirectory(directory.resolve("real-world-parent"));
        Path realWorld = Files.createDirectory(realParent.resolve("world"));
        Path linkedParent = directory.resolve("linked-world-parent");
        try {
            Files.createSymbolicLink(linkedParent, realParent);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            org.junit.jupiter.api.Assumptions.abort(
                    "Directory symbolic links are unavailable in this environment: " + exception.getMessage());
        }

        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(linkedParent.resolve("world"), digest("bundle-v1")));
        assertFalse(Files.exists(realWorld.resolve("therian-worldgen.bundle.sha256")));
    }

    @Test
    void usesCreationTimeWhenDirectoryFileKeysAreUnavailable() {
        FileTime created = FileTime.fromMillis(1234L);
        BasicFileAttributes same = new StubDirectoryAttributes(null, created);
        BasicFileAttributes sameAgain = new StubDirectoryAttributes(null, created);
        BasicFileAttributes replaced = new StubDirectoryAttributes(null, FileTime.fromMillis(5678L));
        BasicFileAttributes differentKey = new StubDirectoryAttributes("directory-b", created);
        BasicFileAttributes expectedKey = new StubDirectoryAttributes("directory-a", created);

        assertTrue(TerrainBundlePin.sameDirectoryIdentity(same, sameAgain));
        assertFalse(TerrainBundlePin.sameDirectoryIdentity(same, replaced));
        assertFalse(TerrainBundlePin.sameDirectoryIdentity(expectedKey, differentKey));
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
    void rejectsSymlinkTraversalThroughParentSegments() throws Exception {
        Path realParent = Files.createDirectory(directory.resolve("real-parent"));
        Path nested = Files.createDirectory(realParent.resolve("nested"));
        Path linkedParent = directory.resolve("linked-parent");
        try {
            Files.createSymbolicLink(linkedParent, nested);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            org.junit.jupiter.api.Assumptions.abort(
                    "Directory symbolic links are unavailable in this environment: " + exception.getMessage());
        }

        Path actualWorld = Files.createDirectory(realParent.resolve("world"));
        Path deceptivePath = linkedParent.resolve("..").resolve("world");
        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(deceptivePath, digest("bundle-v1")));
        assertTrue(Files.notExists(actualWorld.resolve("therian-worldgen.bundle.sha256")));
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
    void createsWorldFolderOnlyBelowExistingContainer() throws Exception {
        Path container = Files.createDirectory(directory.resolve("worlds"));
        Path world = container.resolve("therian");

        TerrainBundlePathSafety.createDirectChildDirectory(world);

        assertTrue(Files.isDirectory(world, java.nio.file.LinkOption.NOFOLLOW_LINKS));
    }

    @Test
    void rejectsSymlinkedWorldContainerBeforeCreatingOutsideDirectory() throws Exception {
        Path realContainer = Files.createDirectory(directory.resolve("real-worlds"));
        Path linkedContainer = directory.resolve("linked-worlds");
        try {
            Files.createSymbolicLink(linkedContainer, realContainer);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            org.junit.jupiter.api.Assumptions.abort(
                    "Symbolic links are unavailable in this test environment: " + exception.getMessage());
        }

        assertThrows(IOException.class, () -> TerrainBundlePathSafety.createDirectChildDirectory(
                linkedContainer.resolve("therian")));
        assertTrue(Files.notExists(realContainer.resolve("therian")));
    }

    @Test
    void concurrentWorldFolderCreationAcceptsOnlyOneRealDirectory() throws Exception {
        Path container = Files.createDirectory(directory.resolve("worlds"));
        Path world = container.resolve("therian");
        int workers = 8;
        ExecutorService executor = Executors.newFixedThreadPool(workers);
        CountDownLatch ready = new CountDownLatch(workers);
        CountDownLatch start = new CountDownLatch(1);
        List<Future<?>> futures = new ArrayList<>();
        try {
            for (int index = 0; index < workers; index++) {
                futures.add(executor.submit(() -> {
                    ready.countDown();
                    if (!start.await(5, TimeUnit.SECONDS)) {
                        throw new IOException("timed out waiting for concurrent start");
                    }
                    TerrainBundlePathSafety.createDirectChildDirectory(world);
                    return null;
                }));
            }
            assertTrue(ready.await(5, TimeUnit.SECONDS));
            start.countDown();
            for (Future<?> future : futures) future.get(10, TimeUnit.SECONDS);
        } finally {
            executor.shutdownNow();
            assertTrue(executor.awaitTermination(5, TimeUnit.SECONDS));
        }
        assertTrue(Files.isDirectory(world, java.nio.file.LinkOption.NOFOLLOW_LINKS));
    }

    @Test
    void rejectsRegularFileAtWorldFolderPath() throws Exception {
        Path container = Files.createDirectory(directory.resolve("worlds"));
        Path world = Files.writeString(container.resolve("therian"), "not a directory", StandardCharsets.UTF_8);

        assertThrows(IOException.class, () -> TerrainBundlePathSafety.createDirectChildDirectory(world));
    }

    private static final class StubDirectoryAttributes implements BasicFileAttributes {
        private final Object key;
        private final FileTime creationTime;

        private StubDirectoryAttributes(Object key, FileTime creationTime) {
            this.key = key;
            this.creationTime = creationTime;
        }

        @Override public FileTime lastModifiedTime() { return creationTime; }
        @Override public FileTime lastAccessTime() { return creationTime; }
        @Override public FileTime creationTime() { return creationTime; }
        @Override public boolean isRegularFile() { return false; }
        @Override public boolean isDirectory() { return true; }
        @Override public boolean isSymbolicLink() { return false; }
        @Override public boolean isOther() { return false; }
        @Override public long size() { return 0L; }
        @Override public Object fileKey() { return key; }
    }

    private static byte[] digest(String value) throws Exception {
        return MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8));
    }
}
