package net.therian.core.items;

import net.kyori.adventure.text.Component;
import org.bukkit.Bukkit;
import org.bukkit.NamespacedKey;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.ItemMeta;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.Plugin;

/**
 * Creates and resolves THERIAN items using persistent metadata.
 * Display names and vanilla material are never used as item identity.
 */
public final class ItemIdentityService {
    private final ItemRegistry registry;
    private final NamespacedKey itemIdKey;
    private final NamespacedKey weaponFamilyKey;

    public ItemIdentityService(Plugin plugin, ItemRegistry registry) {
        if (plugin == null || registry == null) {
            throw new IllegalArgumentException("Plugin and item registry are required");
        }
        this.registry = registry;
        this.itemIdKey = new NamespacedKey(plugin, "item_id");
        this.weaponFamilyKey = new NamespacedKey(plugin, "weapon_family");
    }

    public ItemStack create(String id) {
        requirePrimaryThread();
        ItemDefinition definition = registry.get(id);
        if (definition == null) {
            throw new IllegalArgumentException("Unknown THERIAN item ID: " + id);
        }

        ItemStack item = ItemStack.of(definition.material());
        ItemMeta meta = item.getItemMeta();
        if (meta == null) {
            throw new IllegalStateException("Paper did not provide item metadata for " + definition.material());
        }
        meta.displayName(Component.text(definition.displayName()));
        meta.setMaxStackSize(1);
        if (definition.equipmentSlot() != EquipmentSlot.MAIN_HAND
                && definition.equipmentSlot() != EquipmentSlot.OFF_HAND) {
            var equippable = meta.getEquippable();
            equippable.setSlot(toBukkitSlot(definition.equipmentSlot()));
            equippable.setEquipOnInteract(true);
            equippable.setSwappable(true);
            equippable.setDamageOnHurt(true);
            meta.setEquippable(equippable);
        }
        meta.getPersistentDataContainer().set(itemIdKey, PersistentDataType.STRING, definition.id());
        if (definition.weaponFamilyId() != null) {
            meta.getPersistentDataContainer().set(
                    weaponFamilyKey, PersistentDataType.STRING, definition.weaponFamilyId());
        }
        if (!item.setItemMeta(meta)) {
            throw new IllegalStateException("Could not apply THERIAN metadata to item " + definition.id());
        }
        return item;
    }

    /** Returns a registered definition only when the persistent ID is known. */
    public ItemDefinition resolve(ItemStack item) {
        requirePrimaryThread();
        if (item == null || item.getType().isAir() || item.getAmount() != 1 || !item.hasItemMeta()) {
            return null;
        }
        ItemMeta meta = item.getItemMeta();
        if (meta == null) return null;
        String id = meta.getPersistentDataContainer().get(itemIdKey, PersistentDataType.STRING);
        ItemDefinition definition = registry.get(id);
        if (definition == null || item.getType() != definition.material()) return null;
        return definition;
    }

    /**
     * Returns the registered weapon family marker only when it matches the
     * current catalogue definition for this exact THERIAN item.
     */
    public String readWeaponFamilyId(ItemStack item) {
        ItemDefinition definition = resolve(item);
        if (definition == null || definition.weaponFamilyId() == null) return null;
        ItemMeta meta = item.getItemMeta();
        if (meta == null) return null;
        String marker = meta.getPersistentDataContainer().get(weaponFamilyKey, PersistentDataType.STRING);
        return definition.weaponFamilyId().equals(marker) ? marker : null;
    }

    private static void requirePrimaryThread() {
        if (!Bukkit.isPrimaryThread()) {
            throw new IllegalStateException("THERIAN item operations must run on the server thread");
        }
    }

    private static org.bukkit.inventory.EquipmentSlot toBukkitSlot(EquipmentSlot slot) {
        return switch (slot) {
            case HEAD -> org.bukkit.inventory.EquipmentSlot.HEAD;
            case CHEST -> org.bukkit.inventory.EquipmentSlot.CHEST;
            case LEGS -> org.bukkit.inventory.EquipmentSlot.LEGS;
            case FEET -> org.bukkit.inventory.EquipmentSlot.FEET;
            case MAIN_HAND -> org.bukkit.inventory.EquipmentSlot.HAND;
            case OFF_HAND -> org.bukkit.inventory.EquipmentSlot.OFF_HAND;
        };
    }

    public String readId(ItemStack item) {
        ItemDefinition definition = resolve(item);
        return definition == null ? null : definition.id();
    }
}
