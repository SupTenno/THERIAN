package net.therian.core.skills;

import org.bukkit.Material;

/** Weapon proficiency families. No family is locked behind a class or mentor. */
public enum WeaponFamily {
    SWORD("therian:sword"), AXE("therian:axe"), MACE("therian:mace"), BOW("therian:bow"),
    CROSSBOW("therian:crossbow"), TRIDENT("therian:trident"), SPEAR("therian:spear"), STAFF("therian:staff");

    private final String id;
    WeaponFamily(String id) { this.id = id; }
    public String id() { return id; }

    public static WeaponFamily from(Material material) {
        if (material == null) return null;
        String name = material.name();
        if (name.endsWith("_SWORD")) return SWORD;
        if (name.endsWith("_AXE")) return AXE;
        if (name.endsWith("_SPEAR")) return SPEAR;
        if (material == Material.MACE) return MACE;
        if (material == Material.BOW) return BOW;
        if (material == Material.CROSSBOW) return CROSSBOW;
        if (material == Material.TRIDENT) return TRIDENT;
        // Fishing rods and utility rods are not combat staves.
        // Custom weapons use the therian:weapon_family item PDC key.
        return null;
    }

    public static WeaponFamily fromId(String id) {
        if (id == null) return null;
        for (WeaponFamily family : values()) {
            if (family.id.equals(id)) return family;
        }
        return null;
    }

    public static WeaponFamily resolve(Material material, String customId) {
        WeaponFamily customFamily = fromId(customId);
        return customFamily == null ? from(material) : customFamily;
    }
}
