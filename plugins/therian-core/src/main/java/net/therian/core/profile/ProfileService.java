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

    public ProfileService(ProfileStorage storage) {
        this.storage = storage;
        this.executor = Executors.newSingleThreadExecutor(task -> {
            Thread thread = new Thread(task, "THERIAN-Profile-Storage");
            thread.setDaemon(true);
            return thread;
        });
    }

    public CompletableFuture<PlayerProfile> load(UUID playerId, String playerName) {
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

    public CompletableFuture<PlayerProfile> addExperience(UUID playerId, String playerName, long amount) {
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

    @Override
    public void close() {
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
