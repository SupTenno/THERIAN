package net.therian.core.profile;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Path;
import java.time.Duration;
import java.util.UUID;
import java.util.concurrent.CompletionException;

import static org.junit.jupiter.api.Assertions.*;

class ProfileServiceTest {
    @TempDir
    Path directory;

    @Test
    void profileIsPersistedWhenUnloaded() {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        ProfileService service = new ProfileService(storage);
        try {
            PlayerProfile loaded = service.load(playerId, "Adventurer").join();
            assertEquals(1, loaded.level());

            PlayerProfile updated = service.addExperience(playerId, "Adventurer", 100).join();
            assertEquals(2, updated.level());

            service.unload(playerId).join();

            ProfileService restoredService = new ProfileService(storage);
            try {
                PlayerProfile restored = restoredService.load(playerId, "Adventurer").join();
                assertEquals(2, restored.level());
                assertEquals(0, restored.experience());
            } finally {
                restoredService.close();
            }
        } finally {
            service.close();
        }
    }

    @Test
    void closePersistsCachedProfilesAndRejectsNewWork() {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        ProfileService service = new ProfileService(storage, Duration.ofSeconds(2));

        service.load(playerId, "Adventurer").join();
        service.addExperience(playerId, "Adventurer", 175).join();
        service.close();

        assertThrows(CompletionException.class,
                () -> service.load(playerId, "Adventurer").join());

        ProfileService restoredService = new ProfileService(storage);
        try {
            PlayerProfile restored = restoredService.load(playerId, "Adventurer").join();
            assertEquals(2, restored.level());
            assertEquals(75, restored.experience());
        } finally {
            restoredService.close();
        }
    }


    @Test
    void concurrentExperienceAwardsAreSerializedWithoutLostUpdates() {
        UUID playerId = UUID.randomUUID();
        ProfileService service = new ProfileService(new ProfileStorage(directory));
        try {
            service.load(playerId, "Adventurer").join();
            java.util.List<java.util.concurrent.CompletableFuture<PlayerProfile>> updates =
                    new java.util.ArrayList<>();
            for (int i = 0; i < 20; i++) {
                updates.add(service.addExperience(playerId, "Adventurer", 1));
            }

            java.util.concurrent.CompletableFuture.allOf(
                    updates.toArray(java.util.concurrent.CompletableFuture[]::new)
            ).join();

            PlayerProfile profile = service.load(playerId, "Adventurer").join();
            assertEquals(20, profile.experience());
        } finally {
            service.close();
        }
    }

    @Test
    void rejectsNonPositiveExperience() {
        ProfileService service = new ProfileService(new ProfileStorage(directory));
        try {
            assertThrows(CompletionException.class,
                    () -> service.addExperience(UUID.randomUUID(), "Adventurer", 0).join());
        } finally {
            service.close();
        }
    }
}
