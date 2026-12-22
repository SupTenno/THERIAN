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
    void loadoutCountsOnlyItemsInTheirDeclaredSlots() {
        ItemDefinition helmet = new ItemDefinition(
                "therian:armor/iron_helmet", "Железный шлем", org.bukkit.Material.IRON_HELMET,
                EquipmentSlot.HEAD, Map.of(CharacterAttribute.VITALITY, 2));
        ItemDefinition sword = new ItemDefinition(
                "therian:weapons/iron_sword", "Железный меч", org.bukkit.Material.IRON_SWORD,
                EquipmentSlot.MAIN_HAND, Map.of(CharacterAttribute.STRENGTH, 3));

        EquipmentStats result = EquipmentStats.from(Map.of(
                EquipmentSlot.HEAD, helmet,
                EquipmentSlot.MAIN_HAND, sword,
                EquipmentSlot.OFF_HAND, sword));

        assertEquals(3, result.strength());
        assertEquals(2, result.vitality());
        assertEquals(0, result.agility());
        assertEquals(0, result.intelligence());
    }

    @Test
    void rejectsNullLoadoutAndNullSlotKeys() {
        assertThrows(IllegalArgumentException.class, () -> EquipmentStats.from(null));
        var loadout = new java.util.HashMap<EquipmentSlot, ItemDefinition>();
        loadout.put(null, null);
        assertThrows(IllegalArgumentException.class, () -> EquipmentStats.from(loadout));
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
