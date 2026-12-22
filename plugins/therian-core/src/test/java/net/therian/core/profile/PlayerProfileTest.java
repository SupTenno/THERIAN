package net.therian.core.profile;

import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class PlayerProfileTest {
    private final UUID playerId = UUID.fromString("5b7d4d5c-4a13-4c87-9b8b-0e2f9b7d7f12");

    @Test
    void newProfileStartsAtLevelOneWithBaseStats() {
        PlayerProfile profile = PlayerProfile.create(playerId, "Adventurer");

        assertEquals(1, profile.level());
        assertEquals(0, profile.experience());
        assertEquals(5, profile.strength());
        assertEquals(5, profile.vitality());
        assertEquals(5, profile.agility());
        assertEquals(5, profile.intelligence());
    }

    @Test
    void exactThresholdAdvancesLevel() {
        PlayerProfile profile = PlayerProfile.create(playerId, "Adventurer").addExperience(100);

        assertEquals(2, profile.level());
        assertEquals(0, profile.experience());
        assertEquals(150, profile.experienceRequiredForNextLevel());
    }

    @Test
    void largeAwardCanAdvanceMultipleLevels() {
        PlayerProfile profile = PlayerProfile.create(playerId, "Adventurer").addExperience(250);

        assertEquals(3, profile.level());
        assertEquals(0, profile.experience());
    }

    @Test
    void partialExperienceIsRetained() {
        PlayerProfile profile = PlayerProfile.create(playerId, "Adventurer").addExperience(175);

        assertEquals(2, profile.level());
        assertEquals(75, profile.experience());
    }

    @Test
    void rejectsNegativeExperienceAndInvalidStats() {
        PlayerProfile profile = PlayerProfile.create(playerId, "Adventurer");

        assertThrows(IllegalArgumentException.class, () -> profile.addExperience(-1));
        assertThrows(IllegalArgumentException.class, () ->
                new PlayerProfile(playerId, "Adventurer", 1, 0, -1, 5, 5, 5));
        assertThrows(IllegalArgumentException.class, () ->
                new PlayerProfile(playerId, "Adventurer", 1, 100, 5, 5, 5, 5));
        assertThrows(IllegalArgumentException.class, () ->
                new PlayerProfile(playerId, "Adventurer", PlayerProfile.MAX_LEVEL, 1, 5, 5, 5, 5));
    }

    @Test
    void weaponMasteryStopsChangingOnceItReachesTheCap() {
        PlayerProfile profile = PlayerProfile.create(playerId, "Adventurer")
                .addWeaponMastery("therian:sword", 100);

        assertEquals(100, profile.weaponMastery().get("therian:sword"));
        assertSame(profile, profile.addWeaponMastery("therian:sword", 1));
    }

    @Test
    void zeroWeaponMasteryAwardDoesNotCreateAChangedProfile() {
        PlayerProfile profile = PlayerProfile.create(playerId, "Adventurer")
                .addWeaponMastery("therian:bow", 10);

        assertSame(profile, profile.addWeaponMastery("therian:bow", 0));
    }

    @Test
    void levelCapDoesNotOverflow() {
        PlayerProfile profile = new PlayerProfile(playerId, "Adventurer",
                PlayerProfile.MAX_LEVEL, 0, 5, 5, 5, 5).addExperience(500);

        assertEquals(PlayerProfile.MAX_LEVEL, profile.level());
        assertEquals(0, profile.experience());
        assertEquals(0, profile.experienceRequiredForNextLevel());
    }
}
