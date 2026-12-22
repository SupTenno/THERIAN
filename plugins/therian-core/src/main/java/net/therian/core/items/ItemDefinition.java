package net.therian.core.items;

import net.therian.core.profile.CharacterAttribute;
import org.bukkit.Material;

import java.util.Map;

/** Immutable definition for a server-owned item type. The namespaced ID is its identity. */
public record ItemDefinition(
        String id,
        String displayName,
        Material material,
        EquipmentSlot equipmentSlot,
        Map<CharacterAttribute, Integer> attributeBonuses
) {
    /** Compatibility constructor for definitions without attribute bonuses. */
    public ItemDefinition(String id, String displayName, Material material, EquipmentSlot equipmentSlot) {
        this(id, displayName, material, equipmentSlot, Map.of());
    }

    public ItemDefinition {
        if (id == null || !id.matches("[a-z0-9_.-]+:[a-z0-9_./-]+")) {
            throw new IllegalArgumentException("Item ID must be a valid namespaced ID");
        }
        if (displayName == null || displayName.isBlank()) {
            throw new IllegalArgumentException("Item display name cannot be blank");
        }
        if (material == null || material.isAir() || !material.isItem()) {
            throw new IllegalArgumentException("Item material must be a non-air material");
        }
        if (equipmentSlot == null) {
            throw new IllegalArgumentException("Equipment slot cannot be null");
        }
        if (attributeBonuses == null) {
            throw new IllegalArgumentException("Attribute bonuses cannot be null");
        }
        for (var entry : attributeBonuses.entrySet()) {
            if (entry.getKey() == null || entry.getValue() == null) {
                throw new IllegalArgumentException("Attribute bonus entries cannot be null");
            }
        }
        attributeBonuses = Map.copyOf(attributeBonuses);
    }
}
