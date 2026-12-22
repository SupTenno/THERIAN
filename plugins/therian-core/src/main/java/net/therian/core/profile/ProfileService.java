package net.therian.core.profile;

import java.io.IOException;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/**
 * Serializes profile file access away from the Minecraft server thread.
 * No Bukkit/Paper objects are accepted or accessed by this service.
 */
public final class ProfileService implements AutoCloseable {
    private final ProfileStorage storage;
    private final ExecutorService executor;
    private final Map<UUID, PlayerProfile> cache = new HashMap<>();
    private final Object lifecycleLock = new Object();
    private boolean backupBarrier;

    public ProfileService(ProfileStorage storage) {
        this.storage = storage;
        this.executor = Executors.newSingleThreadExecutor(task -> {
            Thread thread = new Thread(task, "THERIAN-Profile-Storage");
            thread.setDaemon(true);
            return thread;
        });
    }

    public CompletableFuture<PlayerProfile> load(UUID playerId, String playerName) {
        synchronized (lifecycleLock) {
            if (backupBarrier) return CompletableFuture.failedFuture(
                    new IllegalStateException("Profile storage is paused for a consistent backup snapshot"));
            return CompletableFuture.supplyAsync(() -> {
            PlayerProfile profile = cache.get(playerId);
            if (profile == null) {
                try {
                    profile = storage.load(playerId, playerName);
                } catch (IOException | RuntimeException exception) {
                    throw new ProfileStorageException("Could not load profile " + playerId, exception);
                }
            } else {
                profile = profile.withName(playerName);
            }

            try {
                storage.save(profile);
            } catch (IOException exception) {
                throw new ProfileStorageException("Could not save profile " + playerId, exception);
            }
            cache.put(playerId, profile);
            return profile;
            }, executor);
        }
    }

    public CompletableFuture<PlayerProfile> addExperience(UUID playerId, String playerName, long amount) {
        synchronized (lifecycleLock) {
            if (backupBarrier) return CompletableFuture.failedFuture(
                    new IllegalStateException("Profile storage is paused for a consistent backup snapshot"));
            return CompletableFuture.supplyAsync(() -> {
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
                throw new ProfileStorageException("Could not update profile " + playerId, exception);
            }
            }, executor);
        }
    }

    /**
     * Stops accepting profile operations and flushes all cached profiles on the
     * serialized storage executor. The returned token must be closed after the
     * filesystem snapshot has been created.
     */
    public CompletableFuture<BackupBarrier> beginBackupBarrier() {
        synchronized (lifecycleLock) {
            if (backupBarrier) return CompletableFuture.failedFuture(
                    new IllegalStateException("A profile backup barrier is already active"));
            backupBarrier = true;
            return CompletableFuture.supplyAsync(() -> {
                try {
                    for (PlayerProfile profile : cache.values()) {
                        storage.save(profile);
                    }
                    return new BackupBarrier(this);
                } catch (IOException | RuntimeException exception) {
                    synchronized (lifecycleLock) {
                        backupBarrier = false;
                    }
                    throw new ProfileStorageException("Could not flush profiles for backup", exception);
                }
            }, executor);
        }
    }

    public boolean isBackupBarrierActive() {
        synchronized (lifecycleLock) {
            return backupBarrier;
        }
    }

    private void releaseBackupBarrier() {
        synchronized (lifecycleLock) {
            backupBarrier = false;
        }
    }

    public static final class BackupBarrier implements AutoCloseable {
        private ProfileService owner;

        private BackupBarrier(ProfileService owner) {
            this.owner = owner;
        }

        @Override
        public synchronized void close() {
            if (owner == null) return;
            owner.releaseBackupBarrier();
            owner = null;
        }
    }

    @Override
    public void close() {
        synchronized (lifecycleLock) {
            backupBarrier = false;
        }
        executor.shutdown();
        try {
            if (!executor.awaitTermination(5, TimeUnit.SECONDS)) {
                executor.shutdownNow();
            }
        } catch (InterruptedException exception) {
            executor.shutdownNow();
            Thread.currentThread().interrupt();
        }
    }

    public static final class ProfileStorageException extends RuntimeException {
        public ProfileStorageException(String message, Throwable cause) {
            super(message, cause);
        }
    }
}
