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
    void customFamilyRequiresMatchingPersistentMarker() {
        assertSame(WeaponFamily.STAFF,
                WeaponFamily.resolve(Material.IRON_SWORD, "therian:staff", "therian:staff"));
        assertNull(WeaponFamily.resolve(Material.IRON_SWORD, "therian:staff", null));
        assertNull(WeaponFamily.resolve(Material.IRON_SWORD, "therian:staff", "therian:sword"));
        assertNull(WeaponFamily.resolve(Material.IRON_SWORD, "therian:wand", "therian:wand"));
    }

    @Test
    void customItemsWithoutExplicitFamilyKeepMaterialFallback() {
        assertSame(WeaponFamily.SWORD, WeaponFamily.resolve(Material.IRON_SWORD, null, null));
        assertNull(WeaponFamily.resolve(Material.STICK, null, null));
    }

    @Test
    void vanillaMaterialDetectionRemainsAvailable() {
        assertSame(WeaponFamily.SWORD, WeaponFamily.from(Material.IRON_SWORD));
        assertSame(WeaponFamily.BOW, WeaponFamily.from(Material.BOW));
        assertNull(WeaponFamily.from(Material.STICK));
    }
}
