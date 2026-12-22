package net.therian.core.skills;

import java.util.Objects;
import java.util.function.Consumer;
import java.util.function.Supplier;

/** Keeps a newly spawned temporary entity from leaking when its cleanup task cannot be scheduled. */
final class TemporaryEntityLifecycle {
    private TemporaryEntityLifecycle() {
    }

    static <T> T spawnAndSchedule(
            Supplier<T> spawn,
            Consumer<T> schedule,
            Consumer<T> cleanup) {
        Objects.requireNonNull(spawn, "spawn");
        Objects.requireNonNull(schedule, "schedule");
        Objects.requireNonNull(cleanup, "cleanup");

        T entity = Objects.requireNonNull(spawn.get(), "spawned entity");
        try {
            schedule.accept(entity);
            return entity;
        } catch (RuntimeException schedulingFailure) {
            try {
                cleanup.accept(entity);
            } catch (RuntimeException cleanupFailure) {
                schedulingFailure.addSuppressed(cleanupFailure);
            }
            throw schedulingFailure;
        }
    }
}
