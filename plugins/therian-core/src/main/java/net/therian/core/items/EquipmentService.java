package net.therian.core.items;

import net.therian.core.profile.CharacterAttribute;
import net.therian.core.profile.PlayerProfile;
import org.bukkit.Bukkit;
import org.bukkit.entity.Player;
import org.bukkit.inventory.ItemStack;

import java.util.EnumMap;
import java.util.Map;

/**
 * Reads only the six actual equipment positions. Bukkit inventory access must
 * happen on the server thread; this service must never be called asynchronously.
 */
public final class EquipmentService {
    private final ItemIdentityService identities;

    public EquipmentService(ItemIdentityService identities) {
        if (identities == null) throw new IllegalArgumentException("Item identity service is required");
        this.identities = identities;
    }

    public EquipmentStats bonuses(Player player) {
        if (player == null) throw new IllegalArgumentException("Player cannot be null");
        if (!Bukkit.isPrimaryThread()) {
            throw new IllegalStateException("Player equipment must be read on the server thread");
        }
        var inventory = player.getInventory();
        Map<EquipmentSlot, ItemDefinition> equipped = new EnumMap<>(EquipmentSlot.class);
        put(equipped, EquipmentSlot.HEAD, inventory.getHelmet());
        put(equipped, EquipmentSlot.CHEST, inventory.getChestplate());
        put(equipped, EquipmentSlot.LEGS, inventory.getLeggings());
        put(equipped, EquipmentSlot.FEET, inventory.getBoots());
        put(equipped, EquipmentSlot.MAIN_HAND, inventory.getItemInMainHand());
        put(equipped, EquipmentSlot.OFF_HAND, inventory.getItemInOffHand());
        return EquipmentStats.from(equipped);
    }

    public CharacterStats effectiveStats(Player player, PlayerProfile profile) {
        if (profile == null) throw new IllegalArgumentException("Profile cannot be null");
        EquipmentStats bonus = bonuses(player);
        return new CharacterStats(
                Math.addExact(profile.strength(), bonus.strength()),
                Math.addExact(profile.vitality(), bonus.vitality()),
                Math.addExact(profile.agility(), bonus.agility()),
                Math.addExact(profile.intelligence(), bonus.intelligence())
        );
    }

    private void put(Map<EquipmentSlot, ItemDefinition> equipped, EquipmentSlot slot, ItemStack stack) {
        ItemDefinition definition = identities.resolve(stack);
        if (definition != null) equipped.put(slot, definition);
    }

    public record CharacterStats(long strength, long vitality, long agility, long intelligence) {
        /** Source-compatible constructor for callers using integer base stats. */
        public CharacterStats(int strength, int vitality, int agility, int intelligence) {
            this((long) strength, vitality, agility, intelligence);
        }

        public long get(CharacterAttribute attribute) {
            return switch (attribute) {
                case STRENGTH -> strength;
                case VITALITY -> vitality;
                case AGILITY -> agility;
                case INTELLIGENCE -> intelligence;
            };
        }
    }
}
