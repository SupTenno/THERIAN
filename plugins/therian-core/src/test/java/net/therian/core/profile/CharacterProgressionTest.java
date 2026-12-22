package net.therian.core.profile;

import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class CharacterProgressionTest {
    @Test
    void attributePointsAreGrantedAndSpentExactlyOnce() {
        PlayerProfile original = PlayerProfile.create(UUID.randomUUID(), "Adventurer");
        PlayerProfile updated = original.grantAttributePoints(2)
                .allocateAttributePoint(CharacterAttribute.STRENGTH)
                .allocateAttributePoint(CharacterAttribute.VITALITY);

        assertEquals(5, original.strength());
        assertEquals(5, original.vitality());
        assertEquals(6, updated.strength());
        assertEquals(6, updated.vitality());
        assertEquals(0, updated.unspentAttributePoints());
    }

    @Test
    void cannotSpendUnownedAttributePoint() {
        PlayerProfile profile = PlayerProfile.create(UUID.randomUUID(), "Adventurer");

        assertThrows(InsufficientAttributePointsException.class,
                () -> profile.allocateAttributePoint(CharacterAttribute.INTELLIGENCE));
    }

    @Test
    void rejectsInvalidPointGrantsAndOverflow() {
        PlayerProfile profile = PlayerProfile.create(UUID.randomUUID(), "Adventurer");

        assertThrows(IllegalArgumentException.class, () -> profile.grantAttributePoints(0));
        assertThrows(ArithmeticException.class,
                () -> profile.grantAttributePoints(Integer.MAX_VALUE).grantAttributePoints(1));
    }

    @Test
    void rejectsNullAttribute() {
        PlayerProfile profile = PlayerProfile.create(UUID.randomUUID(), "Adventurer")
                .grantAttributePoints(1);

        assertThrows(IllegalArgumentException.class, () -> profile.allocateAttributePoint(null));
    }

    @Test
    void experienceThresholdsAdvanceOneLevelAtExactBoundary() {
        PlayerProfile levelOne = PlayerProfile.create(UUID.randomUUID(), "Adventurer")
                .addExperience(99);
        assertEquals(1, levelOne.level());
        assertEquals(99, levelOne.experience());

        PlayerProfile levelTwo = levelOne.addExperience(1);
        assertEquals(2, levelTwo.level());
        assertEquals(0, levelTwo.experience());

        PlayerProfile levelThree = levelTwo.addExperience(149);
        assertEquals(2, levelThree.level());
        assertEquals(149, levelThree.experience());

        PlayerProfile levelFour = levelThree.addExperience(1);
        assertEquals(3, levelFour.level());
        assertEquals(0, levelFour.experience());
    }

    @Test
    void experienceCanCrossSeveralLevelsAndRetainRemainder() {
        PlayerProfile updated = PlayerProfile.create(UUID.randomUUID(), "Adventurer")
                .addExperience(375);

        assertEquals(3, updated.level());
        assertEquals(125, updated.experience());
    }

    @Test
    void experienceProgressionStopsAtMaximumLevel() {
        PlayerProfile maximum = new PlayerProfile(
                UUID.randomUUID(), "Adventurer", PlayerProfile.MAX_LEVEL, 0,
                5, 5, 5, 5);
        assertSame(maximum, maximum.addExperience(Long.MAX_VALUE));
    }

    @Test
    void experienceAdditionRejectsNegativeAndLongOverflow() {
        PlayerProfile profile = PlayerProfile.create(UUID.randomUUID(), "Adventurer")
                .addExperience(1);

        assertThrows(IllegalArgumentException.class, () -> profile.addExperience(-1));
        assertThrows(ArithmeticException.class, () -> profile.addExperience(Long.MAX_VALUE));
    }

    @Test
    void attributeValuesCannotOverflow() {
        PlayerProfile profile = new PlayerProfile(
                UUID.randomUUID(), "Adventurer", 1, 0,
                Integer.MAX_VALUE, 5, 5, 5, 1, java.util.Set.of(), java.util.Map.of());

        assertThrows(ArithmeticException.class,
                () -> profile.allocateAttributePoint(CharacterAttribute.STRENGTH));
    }
}
