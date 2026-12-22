package net.therian.core.items;

import org.bukkit.Material;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class ItemRegistryTest {
    @Test
    void registersAndResolvesByStableNamespacedId() {
        ItemRegistry registry = new ItemRegistry();
        ItemDefinition definition = new ItemDefinition(
                "therian:weapons/iron_sword", "Железный меч", Material.IRON_SWORD,
                EquipmentSlot.MAIN_HAND);

        registry.register(definition);

        assertSame(definition, registry.get("therian:weapons/iron_sword"));
        assertNull(registry.get("IRON_SWORD"));
        assertEquals(1, registry.all().size());
    }

    @Test
    void duplicateIdsAreRejectedEvenWhenDisplayNamesDiffer() {
        ItemRegistry registry = new ItemRegistry();
        registry.register(new ItemDefinition(
                "therian:weapons/iron_sword", "Железный меч", Material.IRON_SWORD,
                EquipmentSlot.MAIN_HAND));

        assertThrows(IllegalArgumentException.class, () -> registry.register(
                new ItemDefinition("therian:weapons/iron_sword", "Клинок", Material.NETHERITE_SWORD,
                        EquipmentSlot.MAIN_HAND)));
    }

    @Test
    void itemDefinitionsKeepImmutableAttributeBonuses() {
        var bonuses = new java.util.HashMap<net.therian.core.profile.CharacterAttribute, Integer>();
        bonuses.put(net.therian.core.profile.CharacterAttribute.STRENGTH, 4);
        ItemDefinition definition = new ItemDefinition(
                "therian:weapons/iron_sword", "Железный меч", Material.IRON_SWORD,
                EquipmentSlot.MAIN_HAND, bonuses);
        bonuses.put(net.therian.core.profile.CharacterAttribute.STRENGTH, 99);

        assertEquals(4, definition.attributeBonuses().get(
                net.therian.core.profile.CharacterAttribute.STRENGTH));
        assertThrows(UnsupportedOperationException.class, () ->
                definition.attributeBonuses().put(
                        net.therian.core.profile.CharacterAttribute.AGILITY, 2));
    }

    @Test
    void invalidDefinitionsAreRejected() {
        assertThrows(IllegalArgumentException.class, () -> new ItemDefinition(
                "IRON_SWORD", "Железный меч", Material.IRON_SWORD, EquipmentSlot.MAIN_HAND));
        assertThrows(IllegalArgumentException.class, () -> new ItemDefinition(
                "therian:air", "Воздух", Material.AIR, EquipmentSlot.MAIN_HAND));
        assertThrows(IllegalArgumentException.class, () -> new ItemDefinition(
                "therian:weapon", " ", Material.IRON_SWORD, EquipmentSlot.MAIN_HAND));
    }

    @Test
    void rejectsNonItemMaterialsAndInvalidBonusMaps() {
        assertThrows(IllegalArgumentException.class, () -> new ItemDefinition(
                "therian:invalid", "Бедрок", Material.BEDROCK, EquipmentSlot.MAIN_HAND));
        assertThrows(IllegalArgumentException.class, () -> new ItemDefinition(
                "therian:invalid", "Предмет", Material.STONE, EquipmentSlot.MAIN_HAND, null));

        var bonuses = new java.util.HashMap<net.therian.core.profile.CharacterAttribute, Integer>();
        bonuses.put(net.therian.core.profile.CharacterAttribute.STRENGTH, null);
        assertThrows(IllegalArgumentException.class, () -> new ItemDefinition(
                "therian:invalid", "Предмет", Material.STONE, EquipmentSlot.MAIN_HAND, bonuses));
    }

    @Test
    void registrySnapshotCannotMutateCatalogue() {
        ItemRegistry registry = new ItemRegistry();
        registry.register(new ItemDefinition(
                "therian:armor/iron_helmet", "Железный шлем", Material.IRON_HELMET,
                EquipmentSlot.HEAD));

        var snapshot = registry.all();
        assertThrows(UnsupportedOperationException.class, snapshot::clear);
        assertEquals(1, registry.all().size());
    }
}
