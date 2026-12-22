package net.therian.core.items;

import net.therian.core.profile.CharacterAttribute;

import java.util.Map;

/** Immutable equipment contribution to a character's four base attributes. */
public record EquipmentStats(long strength, long vitality, long agility, long intelligence) {
    /** Source-compatible constructor for callers using integer attribute bonuses. */
    public EquipmentStats(int strength, int vitality, int agility, int intelligence) {
        this((long) strength, vitality, agility, intelligence);
    }

    public static EquipmentStats from(Map<EquipmentSlot, ItemDefinition> equipped) {
        if (equipped == null) throw new IllegalArgumentException("Equipped items cannot be null");
        EquipmentStats result = empty();
        for (var entry : equipped.entrySet()) {
            if (entry.getKey() == null) throw new IllegalArgumentException("Equipment slot cannot be null");
            ItemDefinition definition = entry.getValue();
            if (definition != null && definition.equipmentSlot() == entry.getKey()) {
                result = result.plus(definition.attributeBonuses());
            }
        }
        return result;
    }

    public static EquipmentStats empty() {
        return new EquipmentStats(0, 0, 0, 0);
    }

    public long bonus(CharacterAttribute attribute) {
        return switch (attribute) {
            case STRENGTH -> strength;
            case VITALITY -> vitality;
            case AGILITY -> agility;
            case INTELLIGENCE -> intelligence;
        };
    }

    public EquipmentStats plus(Map<CharacterAttribute, Integer> bonuses) {
        if (bonuses == null) throw new IllegalArgumentException("Bonuses cannot be null");
        if (bonuses.isEmpty()) return this;
        for (var entry : bonuses.entrySet()) {
            if (entry.getKey() == null || entry.getValue() == null) {
                throw new IllegalArgumentException("Attribute bonus entries cannot be null");
            }
        }
        return new EquipmentStats(
                Math.addExact(strength, bonuses.getOrDefault(CharacterAttribute.STRENGTH, 0)),
                Math.addExact(vitality, bonuses.getOrDefault(CharacterAttribute.VITALITY, 0)),
                Math.addExact(agility, bonuses.getOrDefault(CharacterAttribute.AGILITY, 0)),
                Math.addExact(intelligence, bonuses.getOrDefault(CharacterAttribute.INTELLIGENCE, 0))
        );
    }
}
