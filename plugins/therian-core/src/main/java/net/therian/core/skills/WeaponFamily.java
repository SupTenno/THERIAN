package net.therian.core.skills;

import org.bukkit.Material;

/** Weapon proficiency families. No family is locked behind a class or mentor. */
public enum WeaponFamily {
    SWORD("therian:sword"), AXE("therian:axe"), MACE("therian:mace"), BOW("therian:bow"),
    CROSSBOW("therian:crossbow"), TRIDENT("therian:trident"), STAFF("therian:staff");

    private final String id;
    WeaponFamily(String id) { this.id = id; }
    public String id() { return id; }

    public static WeaponFamily fromId(String id) {
        if (id == null) return null;
        for (WeaponFamily family : values()) {
            if (family.id.equals(id)) return family;
        }
        return null;
    }

    /**
     * Resolves a weapon family without silently falling back to the carrier material
     * when a registered custom family marker is missing or does not match.
     */
    static WeaponFamily resolve(Material material, String declaredFamilyId, String storedFamilyId) {
        if (declaredFamilyId != null) {
            if (!declaredFamilyId.equals(storedFamilyId)) return null;
            return fromId(declaredFamilyId);
        }
        return from(material);
    }

    public static WeaponFamily from(Material material) {
        String name = material.name();
        if (name.endsWith("_SWORD")) return SWORD;
        if (name.endsWith("_AXE")) return AXE;
        if (material == Material.MACE) return MACE;
        if (material == Material.BOW) return BOW;
        if (material == Material.CROSSBOW) return CROSSBOW;
        if (material == Material.TRIDENT) return TRIDENT;
        // Fishing rods and utility rods are not combat staves.
        // Custom staves need an explicit PDC weapon-family marker.
        return null;
    }
}
