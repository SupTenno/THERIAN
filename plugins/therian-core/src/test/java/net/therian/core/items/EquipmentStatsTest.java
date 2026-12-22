package net.therian.core.items;

import net.therian.core.profile.CharacterAttribute;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

class EquipmentStatsTest {
    @Test
    void sumsOnlyDeclaredAttributeBonuses() {
        EquipmentStats result = EquipmentStats.empty().plus(Map.of(
                CharacterAttribute.STRENGTH, 3,
                CharacterAttribute.AGILITY, 2));

        assertEquals(3, result.strength());
        assertEquals(0, result.vitality());
        assertEquals(2, result.agility());
        assertEquals(0, result.intelligence());
    }

    @Test
    void usesExactArithmeticToRejectOverflow() {
        EquipmentStats current = new EquipmentStats(Integer.MAX_VALUE, 0, 0, 0);
        assertThrows(ArithmeticException.class,
                () -> current.plus(Map.of(CharacterAttribute.STRENGTH, 1)));
    }

    @Test
    void nullBonusEntriesAreRejected() {
        var bonuses = new java.util.HashMap<CharacterAttribute, Integer>();
        bonuses.put(CharacterAttribute.STRENGTH, null);
        assertThrows(IllegalArgumentException.class, () -> EquipmentStats.empty().plus(bonuses));
    }

    @Test
    void nullBonusesAreRejected() {
        assertThrows(IllegalArgumentException.class, () -> EquipmentStats.empty().plus(null));
    }
}
