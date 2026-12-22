package net.therian.core.profile;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Path;
import java.util.UUID;
import java.util.concurrent.CompletionException;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.*;

class WeaponMasteryPersistenceTest {
    @TempDir
    Path directory;

    @Test
    void failedMasteryWriteDoesNotPublishCacheAndCanBeRetried() {
        UUID playerId = UUID.randomUUID();
        AtomicInteger saves = new AtomicInteger();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) {
                return PlayerProfile.create(id, name);
            }

            @Override
            public void save(PlayerProfile profile) throws IOException {
                if (saves.incrementAndGet() == 2) {
                    throw new IOException("Simulated mastery write failure");
                }
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(playerId, "Adventurer").join();

            assertThrows(CompletionException.class,
                    () -> service.addWeaponMastery(playerId, "Adventurer", "therian:sword", 1).join());
            assertEquals(ProfileState.READY, service.state(playerId));

            PlayerProfile retried = service.addWeaponMastery(
                    playerId, "Adventurer", "therian:sword", 1).join();
            assertEquals(1, retried.weaponMastery().get("therian:sword"));
            assertEquals(3, saves.get());

            PlayerProfile snapshot = service.snapshot(playerId, "Adventurer").join();
            assertEquals(1, snapshot.weaponMastery().get("therian:sword"));
        } finally {
            service.close();
        }
    }

    @Test
    void masteryUpdateQueuedBeforeUnloadSurvivesReload() {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        ProfileService service = new ProfileService(storage);
        try {
            service.load(playerId, "Adventurer").join();

            var masteryUpdate = service.addWeaponMastery(
                    playerId, "Adventurer", "therian:bow", 7);
            var unload = service.unload(playerId);

            assertEquals(7, masteryUpdate.join().weaponMastery().get("therian:bow"));
            unload.join();
            assertEquals(ProfileState.NOT_LOADED, service.state(playerId));
        } finally {
            service.close();
        }

        ProfileService restored = new ProfileService(storage);
        try {
            PlayerProfile loaded = restored.load(playerId, "Adventurer").join();
            assertEquals(7, loaded.weaponMastery().get("therian:bow"));
        } finally {
            restored.close();
        }
    }
}
