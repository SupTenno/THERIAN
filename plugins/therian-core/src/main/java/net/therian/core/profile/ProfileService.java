package net.therian.core.profile;

import java.io.IOException;
import java.time.Duration;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Owns profile lifecycle and serializes all storage/cache access away from the
 * Minecraft server thread. Bukkit/Paper objects must never enter this service.
 */
public final class ProfileService implements AutoCloseable {
    private final ProfileRepository storage;
    private final ExecutorService executor;
    private final Duration shutdownTimeout;
    private final Map<UUID, PlayerProfile> cache = new HashMap<>();
    private final Map<UUID, ProfileState> states = new ConcurrentHashMap<>();
    private final AtomicBoolean closing = new AtomicBoolean();

    public ProfileService(ProfileRepository storage) {
        this(storage, Duration.ofSeconds(30));
    }

    public ProfileService(ProfileRepository storage, Duration shutdownTimeout) {
        if (storage == null) {
            throw new IllegalArgumentException("storage cannot be null");
        }
        if (shutdownTimeout == null || shutdownTimeout.isNegative() || shutdownTimeout.isZero()) {
            throw new IllegalArgumentException("shutdownTimeout must be positive");
        }
        this.storage = storage;
        this.shutdownTimeout = shutdownTimeout;
        this.executor = Executors.newSingleThreadExecutor(task -> {
            Thread thread = new Thread(task, "THERIAN-Profile-Storage");
            thread.setDaemon(true);
            return thread;
        });
    }

    /**
     * Returns the last published lifecycle state without blocking.
     * READY means a profile is available in this service's cache.
     */
    public ProfileState state(UUID playerId) {
        if (playerId == null) {
            throw new IllegalArgumentException("playerId cannot be null");
        }
        return states.getOrDefault(playerId, ProfileState.NOT_LOADED);
    }

    /**
     * Completes with a usable profile only after loading and the initial save
     * have succeeded. Callers must wait for this future before using the profile.
     */
    public CompletableFuture<PlayerProfile> load(UUID playerId, String playerName) {
        if (closing.get()) {
            return failed(new IllegalStateException("Profile service is shutting down"));
        }
        if (state(playerId) != ProfileState.READY) {
            states.put(playerId, ProfileState.LOADING);
        }
        CompletableFuture<PlayerProfile> future = supplyAsync(() -> {
            try {
                PlayerProfile profile = cache.get(playerId);
                if (profile == null) {
                    try {
                        profile = storage.load(playerId, playerName);
                    } catch (IOException | RuntimeException exception) {
                        throw failure("Could not load profile " + playerId, exception);
                    }
                } else {
                    profile = profile.withName(playerName);
                }

                try {
                    storage.save(profile);
                } catch (IOException exception) {
                    throw failure("Could not save profile " + playerId, exception);
                }
                cache.put(playerId, profile);
                states.put(playerId, ProfileState.READY);
                return profile;
            } catch (RuntimeException exception) {
                states.put(playerId, ProfileState.FAILED);
                throw exception;
            }
        });
        future.whenComplete((profile, error) -> {
            if (error != null) {
                states.put(playerId, ProfileState.FAILED);
            }
        });
        return future;
    }

    public CompletableFuture<PlayerProfile> addExperience(UUID playerId, String playerName, long amount) {
        if (amount <= 0) {
            return failed(new IllegalArgumentException("Experience amount must be positive"));
        }
        if (closing.get()) {
            return failed(new IllegalStateException("Profile service is shutting down"));
        }
        if (state(playerId) != ProfileState.READY) {
            states.put(playerId, ProfileState.LOADING);
        }
        CompletableFuture<PlayerProfile> future = supplyAsync(() -> {
            try {
                PlayerProfile current = cache.get(playerId);
                if (current == null) {
                    current = storage.load(playerId, playerName);
                } else {
                    current = current.withName(playerName);
                }
                PlayerProfile updated = current.addExperience(amount);
                storage.save(updated);
                cache.put(playerId, updated);
                states.put(playerId, ProfileState.READY);
                return updated;
            } catch (IOException | RuntimeException exception) {
                states.put(playerId, ProfileState.FAILED);
                throw failure("Could not update profile " + playerId, exception);
            }
        });
        future.whenComplete((profile, error) -> {
            if (error != null) {
                states.put(playerId, ProfileState.FAILED);
            }
        });
        return future;
    }

    /**
     * Persists and removes a player's cached profile after their quit event.
     * Because all operations share one executor, this runs after earlier
     * queued loads/updates for the same service.
     */
    public CompletableFuture<Void> unload(UUID playerId) {
        if (closing.get()) {
            return CompletableFuture.completedFuture(null);
        }
        if (state(playerId) == ProfileState.READY) {
            states.put(playerId, ProfileState.LOADING);
        }
        CompletableFuture<Void> future = runAsync(() -> {
            PlayerProfile profile = cache.remove(playerId);
            if (profile == null) {
                states.put(playerId, ProfileState.NOT_LOADED);
                return;
            }
            try {
                storage.save(profile);
                states.put(playerId, ProfileState.NOT_LOADED);
            } catch (IOException exception) {
                cache.put(playerId, profile);
                states.put(playerId, ProfileState.READY);
                throw failure("Could not save profile while unloading " + playerId, exception);
            }
        });
        future.whenComplete((unused, error) -> {
            if (error != null && state(playerId) == ProfileState.LOADING) {
                states.put(playerId, ProfileState.READY);
            }
        });
        return future;
    }

    /**
     * Waits for queued operations and persists all cached profiles.
     */
    @Override
    public void close() {
        if (!closing.compareAndSet(false, true)) {
            return;
        }

        var finalSave = executor.submit(() -> {
            for (PlayerProfile profile : cache.values()) {
                try {
                    storage.save(profile);
                } catch (IOException exception) {
                    throw failure("Could not save profile during shutdown " + profile.playerId(), exception);
                }
            }
        });
        executor.shutdown();
        long deadline = System.nanoTime() + shutdownTimeout.toNanos();
        try {
            finalSave.get(shutdownTimeout.toNanos(), TimeUnit.NANOSECONDS);
            long remaining = deadline - System.nanoTime();
            if (remaining <= 0 || !executor.awaitTermination(remaining, TimeUnit.NANOSECONDS)) {
                executor.shutdownNow();
                throw new IllegalStateException("Profile storage executor did not stop before timeout");
            }
        } catch (InterruptedException exception) {
            executor.shutdownNow();
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Interrupted while saving profiles during shutdown", exception);
        } catch (ExecutionException exception) {
            executor.shutdownNow();
            throw new IllegalStateException("Failed to save profiles during shutdown", exception.getCause());
        } catch (TimeoutException exception) {
            executor.shutdownNow();
            throw new IllegalStateException("Timed out while saving profiles during shutdown", exception);
        }
    }

    private <T> CompletableFuture<T> supplyAsync(java.util.function.Supplier<T> task) {
        try {
            return CompletableFuture.supplyAsync(task, executor);
        } catch (RejectedExecutionException exception) {
            return failed(exception);
        }
    }

    private CompletableFuture<Void> runAsync(Runnable task) {
        try {
            return CompletableFuture.runAsync(task, executor);
        } catch (RejectedExecutionException exception) {
            return failed(exception);
        }
    }

    private static ProfileStorageException failure(String message, Throwable cause) {
        return new ProfileStorageException(message, cause);
    }

    private static <T> CompletableFuture<T> failed(Throwable throwable) {
        CompletableFuture<T> future = new CompletableFuture<>();
        future.completeExceptionally(throwable);
        return future;
    }

    public static final class ProfileStorageException extends RuntimeException {
        public ProfileStorageException(String message, Throwable cause) {
            super(message, cause);
        }
    }
}
