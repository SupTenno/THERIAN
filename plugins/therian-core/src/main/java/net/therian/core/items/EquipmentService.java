package net.therian.core.items;

import net.therian.core.profile.CharacterAttribute;
import net.therian.core.profile.PlayerProfile;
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
        var inventory = player.getInventory();
        EquipmentStats result = EquipmentStats.empty();
        result = add(result, inventory.getHelmet(), EquipmentSlot.HEAD);
        result = add(result, inventory.getChestplate(), EquipmentSlot.CHEST);
        result = add(result, inventory.getLeggings(), EquipmentSlot.LEGS);
        result = add(result, inventory.getBoots(), EquipmentSlot.FEET);
        result = add(result, inventory.getItemInMainHand(), EquipmentSlot.MAIN_HAND);
        result = add(result, inventory.getItemInOffHand(), EquipmentSlot.OFF_HAND);
        return result;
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

    private EquipmentStats add(EquipmentStats current, ItemStack stack, EquipmentSlot actualSlot) {
        ItemDefinition definition = identities.resolve(stack);
        if (definition == null || definition.equipmentSlot() != actualSlot) return current;
        return current.plus(definition.attributeBonuses());
    }

    public record CharacterStats(int strength, int vitality, int agility, int intelligence) {
        public int get(CharacterAttribute attribute) {
            return switch (attribute) {
                case STRENGTH -> strength;
                case VITALITY -> vitality;
                case AGILITY -> agility;
                case INTELLIGENCE -> intelligence;
            };
        }
    }
}
