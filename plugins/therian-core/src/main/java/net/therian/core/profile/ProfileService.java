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
import java.util.concurrent.Future;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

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
    private final Map<UUID, Integer> pendingOperations = new HashMap<>();
    private final Object lifecycleLock = new Object();
    private boolean closing;
    private Future<?> shutdownTask;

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
        try {
            shutdownTimeout.toNanos();
        } catch (ArithmeticException exception) {
            throw new IllegalArgumentException("shutdownTimeout is too large", exception);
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
        if (playerId == null || playerName == null || playerName.isBlank()) {
            return failed(new IllegalArgumentException("playerId and playerName are required"));
        }
        synchronized (lifecycleLock) {
            if (closing) {
                return failed(new IllegalStateException("Profile service is shutting down"));
            }
            registerOperation(playerId);
            return supplyAsync(() -> {
                try {
                    PlayerProfile profile = cache.get(playerId);
                    if (profile == null) {
                        profile = storage.load(playerId, playerName);
                        storage.save(profile);
                        cache.put(playerId, profile);
                    } else if (!profile.playerName().equals(playerName)) {
                        profile = profile.withName(playerName);
                        storage.save(profile);
                        cache.put(playerId, profile);
                    }
                    return profile;
                } catch (IOException | RuntimeException exception) {
                    throw failure("Could not load profile " + playerId, exception);
                } finally {
                    completeOperation(playerId, ProfileState.FAILED);
                }
            });
        }
    }

    public CompletableFuture<PlayerProfile> addExperience(UUID playerId, String playerName, long amount) {
        if (playerId == null || playerName == null || playerName.isBlank()) {
            return failed(new IllegalArgumentException("playerId and playerName are required"));
        }
        if (amount <= 0) {
            return failed(new IllegalArgumentException("Experience amount must be positive"));
        }
        synchronized (lifecycleLock) {
            if (closing) {
                return failed(new IllegalStateException("Profile service is shutting down"));
            }
            registerOperation(playerId);
            return supplyAsync(() -> {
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
                    return updated;
                } catch (IOException | RuntimeException exception) {
                    throw failure("Could not update profile " + playerId, exception);
                } finally {
                    completeOperation(playerId, ProfileState.FAILED);
                }
            });
        }
    }

    /** Reads a profile snapshot through the serialized storage executor. */
    public CompletableFuture<PlayerProfile> snapshot(UUID playerId, String playerName) {
        if (playerId == null || playerName == null || playerName.isBlank()) {
            return failed(new IllegalArgumentException("playerId and playerName are required"));
        }
        synchronized (lifecycleLock) {
            if (closing) return failed(new IllegalStateException("Profile service is shutting down"));
            registerOperation(playerId);
            return supplyAsync(() -> {
                try {
                    PlayerProfile cached = cache.get(playerId);
                    PlayerProfile profile = currentProfile(playerId, playerName);
                    if (cached == null || !cached.playerName().equals(playerName)) {
                        storage.save(profile);
                    }
                    cache.put(playerId, profile);
                    return profile;
                } catch (IOException | RuntimeException exception) {
                    throw failure("Could not read profile " + playerId, exception);
                } finally {
                    completeOperation(playerId, ProfileState.FAILED);
                }
            });
        }
    }

    /**
     * Reads the last persisted profile from the repository, bypassing the in-memory
     * cache. This is used to reconcile an ambiguous save result; it is serialized
     * with normal profile operations and never publishes stale disk data to cache.
     */
    public CompletableFuture<PlayerProfile> readPersisted(UUID playerId, String playerName) {
        if (playerId == null || playerName == null || playerName.isBlank()) {
            return failed(new IllegalArgumentException("playerId and playerName are required"));
        }
        synchronized (lifecycleLock) {
            if (closing) return failed(new IllegalStateException("Profile service is shutting down"));
            registerOperation(playerId);
            return supplyAsync(() -> {
                try {
                    PlayerProfile persisted = storage.load(playerId, playerName);
                    // A disk-only reconciliation read must not mark a successfully
                    // inspected, uncached profile as FAILED or publish it to cache.
                    completeOperation(playerId, ProfileState.NOT_LOADED);
                    return persisted;
                } catch (IOException | RuntimeException exception) {
                    completeOperation(playerId, ProfileState.FAILED);
                    throw failure("Could not read persisted profile " + playerId, exception);
                }
            });
        }
    }

    public CompletableFuture<PlayerProfile> grantAttributePoints(
            UUID playerId, String playerName, int amount) {
        if (playerId == null || playerName == null || playerName.isBlank() || amount <= 0) {
            return failed(new IllegalArgumentException("Invalid attribute point grant"));
        }
        synchronized (lifecycleLock) {
            if (closing) {
                return failed(new IllegalStateException("Profile service is shutting down"));
            }
            registerOperation(playerId);
            return supplyAsync(() -> {
                try {
                    PlayerProfile updated = currentProfile(playerId, playerName).grantAttributePoints(amount);
                    storage.save(updated);
                    cache.put(playerId, updated);
                    return updated;
                } catch (IOException | RuntimeException exception) {
                    throw failure("Could not grant attribute points for profile " + playerId, exception);
                } finally {
                    completeOperation(playerId, ProfileState.FAILED);
                }
            });
        }
    }

    public CompletableFuture<PlayerProfile> allocateAttributePoint(
            UUID playerId, String playerName, CharacterAttribute attribute) {
        if (playerId == null || playerName == null || playerName.isBlank() || attribute == null) {
            return failed(new IllegalArgumentException("Invalid attribute allocation"));
        }
        synchronized (lifecycleLock) {
            if (closing) {
                return failed(new IllegalStateException("Profile service is shutting down"));
            }
            registerOperation(playerId);
            return supplyAsync(() -> {
                try {
                    PlayerProfile updated = currentProfile(playerId, playerName).allocateAttributePoint(attribute);
                    storage.save(updated);
                    cache.put(playerId, updated);
                    return updated;
                } catch (IOException | RuntimeException exception) {
                    throw failure("Could not allocate attribute point for profile " + playerId, exception);
                } finally {
                    completeOperation(playerId, ProfileState.FAILED);
                }
            });
        }
    }

    public CompletableFuture<PlayerProfile> learnSkill(UUID playerId, String playerName, String skillId) {
        if (playerId == null || playerName == null || playerName.isBlank()
                || skillId == null || !skillId.matches("[a-z0-9_.-]+:[a-z0-9_./-]+")) {
            return failed(new IllegalArgumentException("playerId, playerName and a namespaced skillId are required"));
        }
        synchronized (lifecycleLock) {
            if (closing) return failed(new IllegalStateException("Profile service is shutting down"));
            registerOperation(playerId);
            return supplyAsync(() -> {
                try {
                    PlayerProfile updated = currentProfile(playerId, playerName).learnSkill(skillId);
                    storage.save(updated);
                    cache.put(playerId, updated);
                    return updated;
                } catch (IOException | RuntimeException exception) {
                    throw failure("Could not learn skill for profile " + playerId, exception);
                } finally {
                    completeOperation(playerId, ProfileState.FAILED);
                }
            });
        }
    }

    public CompletableFuture<PlayerProfile> addWeaponMastery(
            UUID playerId, String playerName, String weaponId, int amount) {
        if (playerId == null || playerName == null || playerName.isBlank()
                || weaponId == null || !weaponId.matches("[a-z0-9_.-]+:[a-z0-9_./-]+") || amount < 0) {
            return failed(new IllegalArgumentException("Invalid weapon mastery update"));
        }
        synchronized (lifecycleLock) {
            if (closing) return failed(new IllegalStateException("Profile service is shutting down"));
            registerOperation(playerId);
            return supplyAsync(() -> {
                try {
                    PlayerProfile current = currentProfile(playerId, playerName);
                    PlayerProfile updated = current.addWeaponMastery(weaponId, amount);
                    // An unchanged cached profile needs no write. A profile loaded
                    // from disk still needs to be published into the cache and its
                    // current player name persisted, even when mastery is capped.
                    if (updated == current && cache.get(playerId) == current) {
                        return current;
                    }
                    storage.save(updated);
                    cache.put(playerId, updated);
                    return updated;
                } catch (IOException | RuntimeException exception) {
                    throw failure("Could not update weapon mastery for profile " + playerId, exception);
                } finally {
                    completeOperation(playerId, ProfileState.FAILED);
                }
            });
        }
    }

    private PlayerProfile currentProfile(UUID playerId, String playerName) throws IOException {
        PlayerProfile current = cache.get(playerId);
        if (current == null) return storage.load(playerId, playerName);
        return current.playerName().equals(playerName) ? current : current.withName(playerName);
    }

    /**
     * Persists and removes a player's cached profile after their quit event.
     * Because all operations share one executor, this runs after earlier
     * queued loads/updates for the same service.
     */
    public CompletableFuture<Void> unload(UUID playerId) {
        if (playerId == null) {
            return failed(new IllegalArgumentException("playerId cannot be null"));
        }
        synchronized (lifecycleLock) {
            if (closing) {
                return CompletableFuture.completedFuture(null);
            }
            registerOperation(playerId);
            return runAsync(() -> {
                try {
                    PlayerProfile profile = cache.remove(playerId);
                    if (profile == null) {
                        return;
                    }
                    try {
                        storage.save(profile);
                    } catch (IOException | RuntimeException exception) {
                        cache.put(playerId, profile);
                        throw failure("Could not save profile while unloading " + playerId, exception);
                    }
                } finally {
                    completeOperation(playerId, ProfileState.NOT_LOADED);
                }
            });
        }
    }

    private void registerOperation(UUID playerId) {
        pendingOperations.merge(playerId, 1, Integer::sum);
        states.put(playerId, ProfileState.LOADING);
    }

    /**
     * Called only by the serialized worker. Pending operations keep the public
     * state at LOADING; after the last one, the state reflects the actual cache.
     */
    private void completeOperation(UUID playerId, ProfileState stateWhenNotCached) {
        synchronized (lifecycleLock) {
            int remaining = pendingOperations.getOrDefault(playerId, 1) - 1;
            if (remaining > 0) {
                pendingOperations.put(playerId, remaining);
                states.put(playerId, ProfileState.LOADING);
                return;
            }

            pendingOperations.remove(playerId);
            if (cache.containsKey(playerId)) {
                states.put(playerId, ProfileState.READY);
            } else if (stateWhenNotCached == ProfileState.FAILED) {
                states.put(playerId, ProfileState.FAILED);
            } else {
                states.remove(playerId);
            }
        }
    }

    /**
     * Stops accepting work, waits for already accepted operations, and attempts
     * to persist every cached profile before the executor is terminated.
     */
    @Override
    public void close() {
        var finalSave = beginShutdown();
        if (finalSave == null) {
            return;
        }

        long timeoutNanos = shutdownTimeout.toNanos();
        long startedAt = System.nanoTime();
        try {
            finalSave.get(timeoutNanos, TimeUnit.NANOSECONDS);
            long remaining = timeoutNanos - (System.nanoTime() - startedAt);
            if (remaining <= 0
                    ? !executor.isTerminated()
                    : !executor.awaitTermination(remaining, TimeUnit.NANOSECONDS)) {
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

    /**
     * The lifecycle lock makes the closing check and executor submission one
     * atomic decision relative to shutdown. No accepted operation can land
     * behind the final-save task.
     */
    private Future<?> beginShutdown() {
        synchronized (lifecycleLock) {
            if (closing) {
                return shutdownTask;
            }
            closing = true;
            var finalSave = executor.submit(() -> {
                RuntimeException saveFailure = null;
                for (PlayerProfile profile : cache.values()) {
                    try {
                        storage.save(profile);
                    } catch (IOException | RuntimeException exception) {
                        RuntimeException current = failure(
                                "Could not save profile during shutdown " + profile.playerId(), exception);
                        if (saveFailure == null) {
                            saveFailure = current;
                        } else {
                            saveFailure.addSuppressed(current);
                        }
                    }
                }
                if (saveFailure != null) {
                    throw saveFailure;
                }
            });
            shutdownTask = finalSave;
            executor.shutdown();
            return finalSave;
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
