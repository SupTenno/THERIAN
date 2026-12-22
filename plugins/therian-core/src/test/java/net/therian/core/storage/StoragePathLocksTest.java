package net.therian.core.storage;

import org.junit.jupiter.api.Test;
import java.nio.file.Path;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import static org.junit.jupiter.api.Assertions.*;

class StoragePathLocksTest {
    @Test
    void normalizedAliasesShareOneLock() {
        Path directory = Path.of("data", "profiles");
        try (var first = StoragePathLocks.acquire(directory);
             var second = StoragePathLocks.acquire(directory.resolve(".").normalize())) {
            assertNotNull(first);
            assertNotNull(second);
        }
    }

    @Test
    void differentInstancesCannotEnterSameDirectoryConcurrently() throws Exception {
        Path directory = Path.of("data", "shared-profiles").toAbsolutePath().normalize();
        CountDownLatch firstEntered = new CountDownLatch(1);
        CountDownLatch releaseFirst = new CountDownLatch(1);
        CountDownLatch secondEntered = new CountDownLatch(1);
        AtomicBoolean secondWasBlocked = new AtomicBoolean();

        Thread first = new Thread(() -> {
            try (var ignored = StoragePathLocks.acquire(directory)) {
                firstEntered.countDown();
                try {
                    assertTrue(releaseFirst.await(2, TimeUnit.SECONDS));
                } catch (InterruptedException exception) {
                    Thread.currentThread().interrupt();
                    throw new AssertionError(exception);
                }
            }
        });
        Thread second = new Thread(() -> {
            try {
                assertTrue(firstEntered.await(2, TimeUnit.SECONDS));
                try (var ignored = StoragePathLocks.acquire(directory)) {
                    secondEntered.countDown();
                }
            } catch (InterruptedException exception) {
                Thread.currentThread().interrupt();
                throw new AssertionError(exception);
            }
        });

        first.start();
        second.start();
        assertTrue(firstEntered.await(2, TimeUnit.SECONDS));
        assertFalse(secondEntered.await(100, TimeUnit.MILLISECONDS),
                "The second service instance must wait while the first owns the path lock");
        secondWasBlocked.set(true);
        releaseFirst.countDown();
        first.join(2000);
        second.join(2000);

        assertTrue(secondWasBlocked.get());
        assertFalse(first.isAlive());
        assertFalse(second.isAlive());
        assertEquals(0, secondEntered.getCount());
    }
}
