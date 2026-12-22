package net.therian.core.profile;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Path;
import java.time.Duration;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class ProfileServiceTest {
    @TempDir
    Path directory;

    @Test
    void profileIsPersistedWhenUnloaded() {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        ProfileService service = new ProfileService(storage);

        PlayerProfile loaded = service.load(playerId, "Adventurer").join();
        assertEquals(1, loaded.level());

        PlayerProfile updated = service.addExperience(playerId, "Adventurer", 100).join();
        assertEquals(2, updated.level());

        service.unload(playerId).join();

        PlayerProfile restored = new ProfileService(storage).load(playerId, "Adventurer").join();
        assertEquals(2, restored.level());
        assertEquals(0, restored.experience());
    }

    @Test
    void closePersistsCachedProfilesAndRejectsNewWork() {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        ProfileService service = new ProfileService(storage, Duration.ofSeconds(2));

        service.load(playerId, "Adventurer").join();
        service.addExperience(playerId, "Adventurer", 175).join();
        service.close();

        assertThrows(IllegalStateException.class,
                () -> service.load(playerId, "Adventurer").join());

        ProfileService restoredService = new ProfileService(storage);
        PlayerProfile restored = restoredService.load(playerId, "Adventurer").join();
        assertEquals(2, restored.level());
        assertEquals(75, restored.experience());
        restoredService.close();
    }

    @Test
    void rejectsNonPositiveExperience() {
        ProfileService service = new ProfileService(new ProfileStorage(directory));

        assertThrows(IllegalArgumentException.class,
                () -> service.addExperience(UUID.randomUUID(), "Adventurer", 0).join());

        service.close();
    }
}
