package net.therian.core.profile;

import org.junit.jupiter.api.Test;

import java.util.Set;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class PlayerProfileProgressionTest {
    @Test
    void learnsNamespacedSkillWithoutMutatingOriginalProfile() {
        PlayerProfile original = PlayerProfile.create(UUID.randomUUID(), "Adventurer");
        PlayerProfile updated = original.learnSkill("therian:mage/arcane_bolt");

        assertTrue(updated.learnedSkills().contains("therian:mage/arcane_bolt"));
        assertTrue(original.learnedSkills().isEmpty());
        assertThrows(IllegalStateException.class, () -> updated.learnSkill("therian:mage/arcane_bolt"));
    }

    @Test
    void rejectsMalformedSkillAndWeaponIds() {
        PlayerProfile profile = PlayerProfile.create(UUID.randomUUID(), "Adventurer");
        assertThrows(IllegalArgumentException.class, () -> profile.learnSkill("../admin"));
        assertThrows(IllegalArgumentException.class, () -> profile.addWeaponMastery("sword", 1));
    }

    @Test
    void weaponMasteryIsCappedAndImmutable() {
        PlayerProfile original = PlayerProfile.create(UUID.randomUUID(), "Adventurer");
        PlayerProfile updated = original.addWeaponMastery("therian:sword", 105);

        assertEquals(100, updated.weaponMastery().get("therian:sword"));
        assertTrue(original.weaponMastery().isEmpty());
    }

    @Test
    void profileCollectionsAreDefensiveCopies() {
        var skills = new java.util.HashSet<>(Set.of("therian:mage/arcane_bolt"));
        var mastery = new java.util.HashMap<String, Integer>();
        mastery.put("therian:sword", 20);
        PlayerProfile profile = new PlayerProfile(UUID.randomUUID(), "Adventurer", 1, 0,
                5, 5, 5, 5, skills, mastery);
        skills.clear();
        mastery.clear();

        assertEquals(Set.of("therian:mage/arcane_bolt"), profile.learnedSkills());
        assertEquals(20, profile.weaponMastery().get("therian:sword"));
    }
}
