package net.therian.core.storage;

import org.junit.jupiter.api.Test;

import java.nio.file.Path;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.*;

class StoragePathLocksTest {
    @Test
    void normalizedAliasesShareTheSameExclusiveLock() throws Exception {
        Path directory = Path.of("data", "profiles").toAbsolutePath().normalize();
        Path alias = directory.resolve("child").resolve("..").normalize();
        CountDownLatch firstEntered = new CountDownLatch(1);
        CountDownLatch releaseFirst = new CountDownLatch(1);
        CountDownLatch secondEntered = new CountDownLatch(1);
        AtomicReference<Throwable> threadFailure = new AtomicReference<>();

        Thread first = new Thread(() -> {
            try (var ignored = StoragePathLocks.acquire(directory)) {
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
    }

    @Test
    void differentDirectoriesDoNotShareAPathLock() throws Exception {
        Path firstPath = Path.of("data", "profiles-a").toAbsolutePath().normalize();
        Path secondPath = Path.of("data", "profiles-b").toAbsolutePath().normalize();
        try (var first = StoragePathLocks.acquire(firstPath);
             var second = StoragePathLocks.acquire(secondPath)) {
            assertNotNull(first);
            assertNotNull(second);
        }
    }
}
