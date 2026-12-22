package net.therian.core.profile;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Path;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.*;

class ProfileServiceSkillOperationsTest {
    @TempDir
    Path directory;

    @Test
    void serializesSkillLearningAndWeaponMasteryAndPersistsBoth() {
        UUID id = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        ProfileService service = new ProfileService(storage);
        try {
            service.load(id, "Adventurer").join();
            PlayerProfile learned = service.learnSkill(id, "Adventurer", "therian:mage/arcane_bolt").join();
            assertTrue(learned.learnedSkills().contains("therian:mage/arcane_bolt"));
            assertEquals(ProfileState.READY, service.state(id));

            PlayerProfile mastered = service.addWeaponMastery(id, "Adventurer", "therian:staff", 12).join();
            assertEquals(12, mastered.weaponMastery().get("therian:staff"));

            PlayerProfile snapshot = service.snapshot(id, "Adventurer").join();
            assertTrue(snapshot.learnedSkills().contains("therian:mage/arcane_bolt"));
            assertEquals(12, snapshot.weaponMastery().get("therian:staff"));
        } finally {
            service.close();
        }

        ProfileService restored = new ProfileService(storage);
        try {
            PlayerProfile loaded = restored.load(id, "Adventurer").join();
            assertTrue(loaded.learnedSkills().contains("therian:mage/arcane_bolt"));
            assertEquals(12, loaded.weaponMastery().get("therian:staff"));
        } finally {
            restored.close();
        }
    }


    @Test
    void batchesSeveralWeaponMasteryGainsIntoOneProfileSave() {
        UUID id = UUID.randomUUID();
        AtomicInteger saves = new AtomicInteger();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID playerId, String playerName) {
                return PlayerProfile.create(playerId, playerName);
            }

            @Override
            public void save(PlayerProfile profile) throws IOException {
                saves.incrementAndGet();
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(id, "Adventurer").join();
            assertEquals(1, saves.get(), "Initial profile creation performs one save");

            PlayerProfile updated = service.addWeaponMastery(id, "Adventurer", Map.of(
                    "therian:sword", 4,
                    "therian:bow", 7,
                    "therian:staff", 150
            )).join();

            assertEquals(2, saves.get(), "The complete batch must perform exactly one additional save");
            assertEquals(4, updated.weaponMastery().get("therian:sword"));
            assertEquals(7, updated.weaponMastery().get("therian:bow"));
            assertEquals(100, updated.weaponMastery().get("therian:staff"));
        } finally {
            service.close();
        }
    }

    @Test
    void rejectsInvalidWeaponMasteryBatchWithoutSaving() {
        UUID id = UUID.randomUUID();
        AtomicInteger saves = new AtomicInteger();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID playerId, String playerName) {
                return PlayerProfile.create(playerId, playerName);
            }

            @Override
            public void save(PlayerProfile profile) {
                saves.incrementAndGet();
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(id, "Adventurer").join();
            assertThrows(java.util.concurrent.CompletionException.class, () ->
                    service.addWeaponMastery(id, "Adventurer", Map.of("invalid-id", 1)).join());
            assertEquals(1, saves.get(), "Invalid batch must not trigger a profile write");
        } finally {
            service.close();
        }
    }

    @Test
    void rejectsInvalidSkillAndMasteryUpdates() {
        ProfileService service = new ProfileService(new ProfileStorage(directory));
        try {
            UUID id = UUID.randomUUID();
            assertThrows(java.util.concurrent.CompletionException.class,
                    () -> service.learnSkill(id, "Adventurer", "../bad").join());
            assertThrows(java.util.concurrent.CompletionException.class,
                    () -> service.addWeaponMastery(id, "Adventurer", "sword", 1).join());
            assertThrows(java.util.concurrent.CompletionException.class,
                    () -> service.addWeaponMastery(id, "Adventurer", "therian:sword", -1).join());
        } finally {
            service.close();
        }
    }
}
