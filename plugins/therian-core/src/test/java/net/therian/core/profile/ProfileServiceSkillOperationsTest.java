package net.therian.core.profile;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Path;
import java.util.UUID;
import java.util.concurrent.CompletionException;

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
    void attributePointOperationsAreSerializedAndPersisted() {
        UUID id = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        ProfileService service = new ProfileService(storage);
        try {
            service.load(id, "Adventurer").join();
            PlayerProfile granted = service.grantAttributePoints(id, "Adventurer", 2).join();
            assertEquals(2, granted.unspentAttributePoints());
            PlayerProfile allocated = service.allocateAttributePoint(
                    id, "Adventurer", CharacterAttribute.INTELLIGENCE).join();
            assertEquals(1, allocated.unspentAttributePoints());
            assertEquals(6, allocated.intelligence());
        } finally {
            service.close();
        }

        ProfileService restored = new ProfileService(storage);
        try {
            PlayerProfile loaded = restored.load(id, "Adventurer").join();
            assertEquals(1, loaded.unspentAttributePoints());
            assertEquals(6, loaded.intelligence());
        } finally {
            restored.close();
        }
    }

    @Test
    void concurrentAllocationCannotSpendTheSamePointTwice() {
        UUID id = UUID.randomUUID();
        ProfileService service = new ProfileService(new ProfileStorage(directory));
        try {
            service.load(id, "Adventurer").join();
            service.grantAttributePoints(id, "Adventurer", 1).join();

            var strength = service.allocateAttributePoint(id, "Adventurer", CharacterAttribute.STRENGTH);
            var vitality = service.allocateAttributePoint(id, "Adventurer", CharacterAttribute.VITALITY);

            int successes = 0;
            PlayerProfile result = null;
            try {
                result = strength.join();
                successes++;
            } catch (CompletionException ignored) {
                // The other queued operation may have consumed the only point.
            }
            try {
                result = vitality.join();
                successes++;
            } catch (CompletionException ignored) {
                // Exactly one allocation must fail.
            }

            assertEquals(1, successes);
            PlayerProfile saved = service.snapshot(id, "Adventurer").join();
            assertEquals(0, saved.unspentAttributePoints());
            assertEquals(1, (saved.strength() - 5) + (saved.vitality() - 5));
            assertNotNull(result);
        } finally {
            service.close();
        }
    }

    @Test
    void experienceProgressionPersistsAcrossServiceRestart() {
        UUID id = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        ProfileService service = new ProfileService(storage);
        try {
            service.load(id, "Adventurer").join();
            PlayerProfile progressed = service.addExperience(id, "Adventurer", 375).join();
            assertEquals(3, progressed.level());
            assertEquals(125, progressed.experience());
        } finally {
            service.close();
        }

        ProfileService restored = new ProfileService(storage);
        try {
            PlayerProfile loaded = restored.load(id, "Adventurer").join();
            assertEquals(3, loaded.level());
            assertEquals(125, loaded.experience());
        } finally {
            restored.close();
        }
    }

    @Test
    void cappedWeaponMasteryDoesNotWriteUnchangedProfile() {
        UUID id = UUID.randomUUID();
        java.util.concurrent.atomic.AtomicInteger saves = new java.util.concurrent.atomic.AtomicInteger();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID playerId, String name) {
                return PlayerProfile.create(playerId, name);
            }

            @Override
            public void save(PlayerProfile profile) {
                saves.incrementAndGet();
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(id, "Adventurer").join();
            service.addWeaponMastery(id, "Adventurer", "therian:sword", 100).join();
            int savesAtCap = saves.get();

            PlayerProfile capped = service.addWeaponMastery(
                    id, "Adventurer", "therian:sword", 1).join();

            assertEquals(100, capped.weaponMastery().get("therian:sword"));
            assertEquals(savesAtCap, saves.get(),
                    "A capped mastery family must not trigger another profile write");
        } finally {
            service.close();
        }
    }

    @Test
    void cappedMasteryStillPublishesAnUncachedProfile() {
        UUID id = UUID.randomUUID();
        java.util.concurrent.atomic.AtomicInteger saves = new java.util.concurrent.atomic.AtomicInteger();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID playerId, String name) {
                return PlayerProfile.create(playerId, name)
                        .addWeaponMastery("therian:sword", 100);
            }

            @Override
            public void save(PlayerProfile profile) {
                saves.incrementAndGet();
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            PlayerProfile result = service.addWeaponMastery(
                    id, "Adventurer", "therian:sword", 1).join();

            assertEquals(100, result.weaponMastery().get("therian:sword"));
            assertEquals(ProfileState.READY, service.state(id));
            assertEquals(1, saves.get(),
                    "The first uncached profile operation must publish and persist the loaded profile");
        } finally {
            service.close();
        }
    }

    @Test
    void cannotAllocateMoreAttributePointsThanOwned() {
        ProfileService service = new ProfileService(new ProfileStorage(directory));
        try {
            UUID id = UUID.randomUUID();
            service.load(id, "Adventurer").join();
            CompletionException failure = assertThrows(CompletionException.class,
                    () -> service.allocateAttributePoint(id, "Adventurer", CharacterAttribute.STRENGTH).join());
            assertInstanceOf(ProfileService.ProfileStorageException.class, failure.getCause());
            assertInstanceOf(InsufficientAttributePointsException.class, failure.getCause().getCause());
        } finally {
            service.close();
        }
    }

    @Test
    void rejectsInvalidSkillAndMasteryUpdates() {
        ProfileService service = new ProfileService(new ProfileStorage(directory));
        try {
            UUID id = UUID.randomUUID();
            assertThrows(CompletionException.class,
                    () -> service.learnSkill(id, "Adventurer", "../bad").join());
            assertThrows(CompletionException.class,
                    () -> service.addWeaponMastery(id, "Adventurer", "sword", 1).join());
            assertThrows(CompletionException.class,
                    () -> service.addWeaponMastery(id, "Adventurer", "therian:sword", -1).join());
        } finally {
            service.close();
        }
    }

    @Test
    void unloadRunsAfterQueuedUpdatesAndReloadsThePersistedProfile() {
        UUID id = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        ProfileService service = new ProfileService(storage);
        try {
            service.load(id, "Adventurer").join();

            var grant = service.grantAttributePoints(id, "Adventurer", 3);
            var unload = service.unload(id);

            assertEquals(3, grant.join().unspentAttributePoints());
            unload.join();
            assertEquals(ProfileState.NOT_LOADED, service.state(id));

            PlayerProfile reloaded = service.load(id, "Adventurer").join();
            assertEquals(3, reloaded.unspentAttributePoints());
            assertEquals(ProfileState.READY, service.state(id));
        } finally {
            service.close();
        }
    }
}
