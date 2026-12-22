package net.therian.core.storage;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.*;

class StoragePathLocksTest {
    @TempDir
    Path directory;

    @Test
    void normalizedAliasesShareTheSameExclusiveLock() throws Exception {
        Path storagePath = directory.resolve("data").resolve("profiles");
        Path alias = storagePath.resolve("child").resolve("..").normalize();
        CountDownLatch firstEntered = new CountDownLatch(1);
        CountDownLatch releaseFirst = new CountDownLatch(1);
        CountDownLatch secondEntered = new CountDownLatch(1);
        AtomicReference<Throwable> threadFailure = new AtomicReference<>();

        Thread first = new Thread(() -> {
            try (var ignored = StoragePathLocks.acquire(storagePath)) {
                firstEntered.countDown();
                releaseFirst.await();
            } catch (Throwable throwable) {
                threadFailure.compareAndSet(null, throwable);
            }
        });
        Thread second = new Thread(() -> {
            try {
                assertTrue(firstEntered.await(2, TimeUnit.SECONDS));
                try (var ignored = StoragePathLocks.acquire(alias)) {
                    secondEntered.countDown();
                }
            } catch (Throwable throwable) {
                threadFailure.compareAndSet(null, throwable);
            }
        });

        first.start();
        second.start();
        try {
            assertTrue(firstEntered.await(2, TimeUnit.SECONDS));
            assertFalse(secondEntered.await(100, TimeUnit.MILLISECONDS),
                    "Normalized aliases must serialize on the same lock");
        } finally {
            releaseFirst.countDown();
        }
        first.join(2000);
        second.join(2000);

        assertFalse(first.isAlive());
        assertFalse(second.isAlive());
        assertEquals(0, secondEntered.getCount());
        assertNull(threadFailure.get());
        try (var files = Files.list(storagePath.getParent())) {
            assertEquals(1, files.filter(file -> file.getFileName().toString()
                    .startsWith(".therian-storage-")).count(),
                    "A persistent OS lock file must be created beside the storage directory");
        }
    }

    @Test
    void lockFileLocationStaysStableAfterStorageDirectoryIsCreated() throws Exception {
        Path parent = directory.resolve("new-parent");
        Path storagePath = parent.resolve("profiles");
        assertFalse(Files.exists(parent));

        Path firstLock;
        try (var ignored = StoragePathLocks.acquire(storagePath)) {
            try (var files = Files.list(parent)) {
                firstLock = files.filter(file -> file.getFileName().toString()
                        .startsWith(".therian-storage-")).findFirst().orElseThrow();
            }
            Files.createDirectories(storagePath);
        }

        try (var ignored = StoragePathLocks.acquire(storagePath)) {
            Path secondLock;
            long lockFileCount;
            try (var files = Files.list(parent)) {
                var lockFiles = files.filter(file -> file.getFileName().toString()
                        .startsWith(".therian-storage-")).toList();
                secondLock = lockFiles.get(0);
                lockFileCount = lockFiles.size();
            }
            assertEquals(firstLock, secondLock,
                    "Creating the storage directory must not move the cross-process lock file");
            assertEquals(1, lockFileCount);
        }
    }

    @Test
    void differentDirectoriesDoNotShareAPathLock() throws Exception {
        Path firstPath = directory.resolve("profiles-a");
        Path secondPath = directory.resolve("profiles-b");
        try (var first = StoragePathLocks.acquire(firstPath);
             var second = StoragePathLocks.acquire(secondPath)) {
            assertNotNull(first);
            assertNotNull(second);
        }
    }

    @Test
    void rejectsNullStoragePath() {
        assertThrows(IllegalArgumentException.class, () -> StoragePathLocks.acquire(null));
    }
}
