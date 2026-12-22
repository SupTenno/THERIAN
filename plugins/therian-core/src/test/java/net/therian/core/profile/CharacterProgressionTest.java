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

        assertThrows(IllegalStateException.class,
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
}
