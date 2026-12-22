package net.therian.core.profile;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Path;
import java.util.UUID;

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
    void cannotAllocateMoreAttributePointsThanOwned() {
        ProfileService service = new ProfileService(new ProfileStorage(directory));
        try {
            UUID id = UUID.randomUUID();
            service.load(id, "Adventurer").join();
            assertThrows(java.util.concurrent.CompletionException.class,
                    () -> service.allocateAttributePoint(id, "Adventurer", CharacterAttribute.STRENGTH).join());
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
