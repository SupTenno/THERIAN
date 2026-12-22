package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.*;

class TemporaryEntityLifecycleTest {
    @Test
    void cleanupRunsWhenSchedulingFails() {
        Object entity = new Object();
        RuntimeException schedulingFailure = new IllegalStateException("scheduler rejected task");
        AtomicBoolean cleaned = new AtomicBoolean();

        RuntimeException thrown = assertThrows(RuntimeException.class, () ->
                TemporaryEntityLifecycle.spawnAndSchedule(
                        () -> entity,
                        ignored -> { throw schedulingFailure; },
                        ignored -> cleaned.set(true)));

        assertSame(schedulingFailure, thrown);
        assertTrue(cleaned.get());
        assertEquals(0, thrown.getSuppressed().length);
    }

    @Test
    void cleanupFailureIsSuppressedWithoutHidingSchedulingFailure() {
        Object entity = new Object();
        RuntimeException schedulingFailure = new IllegalStateException("scheduler rejected task");
        RuntimeException cleanupFailure = new IllegalStateException("entity removal failed");

        RuntimeException thrown = assertThrows(RuntimeException.class, () ->
                TemporaryEntityLifecycle.spawnAndSchedule(
                        () -> entity,
                        ignored -> { throw schedulingFailure; },
                        ignored -> { throw cleanupFailure; }));

        assertSame(schedulingFailure, thrown);
        assertArrayEquals(new Throwable[]{cleanupFailure}, thrown.getSuppressed());
    }

    @Test
    void successfulSchedulingReturnsEntityWithoutCleanup() {
        Object entity = new Object();
        AtomicReference<Object> scheduled = new AtomicReference<>();
        AtomicBoolean cleaned = new AtomicBoolean();

        Object result = TemporaryEntityLifecycle.spawnAndSchedule(
                () -> entity,
                scheduled::set,
                ignored -> cleaned.set(true));

        assertSame(entity, result);
        assertSame(entity, scheduled.get());
        assertFalse(cleaned.get());
    }
}
