package net.therian.core.items;

import org.bukkit.Material;

/** Immutable definition for a server-owned item type. The namespaced ID is its identity. */
public record ItemDefinition(
        String id,
        String displayName,
        Material material,
        EquipmentSlot equipmentSlot
) {
    public ItemDefinition {
        if (id == null || !id.matches("[a-z0-9_.-]+:[a-z0-9_./-]+")) {
            throw new IllegalArgumentException("Item ID must be a valid namespaced ID");
        }
        if (displayName == null || displayName.isBlank()) {
            throw new IllegalArgumentException("Item display name cannot be blank");
        }
        if (material == null || material.isAir()) {
            throw new IllegalArgumentException("Item material must be a non-air material");
        }
        if (equipmentSlot == null) {
            throw new IllegalArgumentException("Equipment slot cannot be null");
        }
    }
}
