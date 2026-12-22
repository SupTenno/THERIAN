package net.therian.core.skills;

import org.bukkit.Material;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class WeaponFamilyTest {
    @Test
    void resolvesEverySupportedStableFamilyId() {
        for (WeaponFamily family : WeaponFamily.values()) {
            assertSame(family, WeaponFamily.fromId(family.id()));
        }
    }

    @Test
    void rejectsUnknownFamilyIds() {
        assertNull(WeaponFamily.fromId(null));
        assertNull(WeaponFamily.fromId("therian:wand"));
        assertNull(WeaponFamily.fromId("STAFF"));
    }

    @Test
    void vanillaMaterialDetectionRemainsAvailable() {
        assertSame(WeaponFamily.SWORD, WeaponFamily.from(Material.IRON_SWORD));
        assertSame(WeaponFamily.BOW, WeaponFamily.from(Material.BOW));
        assertNull(WeaponFamily.from(Material.STICK));
    }
}
