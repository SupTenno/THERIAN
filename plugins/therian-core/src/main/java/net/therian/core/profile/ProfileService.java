package net.therian.core.profile;

import java.io.IOException;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/** Serializes all profile mutations and disk I/O on one worker. */
public final class ProfileService implements AutoCloseable {
    private final ProfileStorage storage;
    private final ExecutorService executor;
    private final Map<UUID, PlayerProfile> cache = new HashMap<>();

    public ProfileService(ProfileStorage storage) {
        this.storage = storage;
        this.executor = Executors.newSingleThreadExecutor(task -> {
            Thread thread = new Thread(task, "THERIAN-Profile-Storage");
            thread.setDaemon(false);
            return thread;
        });
    }

    public CompletableFuture<PlayerProfile> load(UUID id, String name) {
        return submit(id, "load", () -> {
            PlayerProfile profile = cache.get(id);
            if (profile == null) profile = storage.load(id, name);
            else profile = profile.withName(name);
            storage.save(profile);
            cache.put(id, profile);
            return profile;
        });
    }

    public CompletableFuture<PlayerProfile> addExperience(UUID id, String name, long amount) {
        return submit(id, "update experience", () -> {
            PlayerProfile updated = current(id, name).addExperience(amount);
            persist(updated);
            return updated;
        });
    }

    public CompletableFuture<PlayerProfile> learnSkill(UUID id, String name, String skillId) {
        return submit(id, "learn skill", () -> {
            PlayerProfile updated = current(id, name).learn(skillId);
            persist(updated);
            return updated;
        });
    }

    public CompletableFuture<PlayerProfile> addWeaponMastery(UUID id, String name, String weaponId, int amount) {
        return submit(id, "update weapon mastery", () -> {
            PlayerProfile updated = current(id, name).addWeaponMastery(weaponId, amount);
            persist(updated);
            return updated;
        });
    }

    public CompletableFuture<PlayerProfile> snapshot(UUID id, String name) {
        return submit(id, "read profile", () -> current(id, name));
    }

    private PlayerProfile current(UUID id, String name) throws IOException {
        PlayerProfile profile = cache.get(id);
        return profile == null ? storage.load(id, name) : profile.withName(name);
    }

    private void persist(PlayerProfile profile) throws IOException {
        storage.save(profile);
        cache.put(profile.playerId(), profile);
    }

    private CompletableFuture<PlayerProfile> submit(UUID id, String operation, IoSupplier<PlayerProfile> action) {
        return CompletableFuture.supplyAsync(() -> {
            try { return action.get(); }
            catch (IOException | RuntimeException exception) {
                throw new ProfileStorageException("Could not " + operation + " for " + id, exception);
            }
        }, executor);
    }

    @Override
    public void close() {
        executor.shutdown();
        try {
            if (!executor.awaitTermination(30, TimeUnit.SECONDS)) {
                executor.shutdownNow();
                if (!executor.awaitTermination(5, TimeUnit.SECONDS))
                    throw new IllegalStateException("Profile storage worker did not stop cleanly");
            }
        } catch (InterruptedException exception) {
            executor.shutdownNow();
            Thread.currentThread().interrupt();
        }
    }

    @FunctionalInterface
    private interface IoSupplier<T> { T get() throws IOException; }

    public static final class ProfileStorageException extends RuntimeException {
        public ProfileStorageException(String message, Throwable cause) { super(message, cause); }
    }
}
