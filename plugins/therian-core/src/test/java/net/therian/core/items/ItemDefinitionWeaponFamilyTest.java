package net.therian.core.items;

import net.therian.core.profile.CharacterAttribute;
import org.bukkit.Material;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;

class ItemDefinitionWeaponFamilyTest {
    @Test
    void acceptsRegisteredWeaponFamilyForMainHandItem() {
        ItemDefinition definition = new ItemDefinition(
                "therian:weapons/oak_staff",
                "Oak Staff",
                Material.STICK,
                EquipmentSlot.MAIN_HAND,
                Map.of(CharacterAttribute.INTELLIGENCE, 2),
                "therian:staff");

        assertEquals("therian:staff", definition.weaponFamilyId());
        assertEquals(2, definition.attributeBonuses().get(CharacterAttribute.INTELLIGENCE));
    }

    @Test
    void legacyConstructorsKeepWeaponFamilyUnset() {
        ItemDefinition legacy = new ItemDefinition(
                "therian:weapons/old_staff", "Old Staff", Material.STICK, EquipmentSlot.MAIN_HAND);
        assertNull(legacy.weaponFamilyId());
    }

    @Test
    void rejectsUnknownWeaponFamilyEvenWhenConstructedDirectly() {
        assertThrows(IllegalArgumentException.class, () -> new ItemDefinition(
                "therian:weapons/unknown",
                "Unknown",
                Material.STICK,
                EquipmentSlot.MAIN_HAND,
                Map.of(),
                "therian:wand"));
    }

    @Test
    void rejectsWeaponFamilyOnNonMainHandItemEvenWhenConstructedDirectly() {
        assertThrows(IllegalArgumentException.class, () -> new ItemDefinition(
                "therian:armor/helmet",
                "Helmet",
                Material.IRON_HELMET,
                EquipmentSlot.HEAD,
                Map.of(),
                "therian:staff"));
    }
}
