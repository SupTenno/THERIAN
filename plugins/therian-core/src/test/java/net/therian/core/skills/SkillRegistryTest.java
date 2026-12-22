package net.therian.core.skills;

import org.junit.jupiter.api.Test;
import org.bukkit.Material;

import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;

class SkillRegistryTest {
    @Test
    void acceptsForwardDeclaredPrerequisitesWhenCatalogueIsComplete() {
        SkillRegistry registry = new SkillRegistry();
        registry.register(skill("therian:test/advanced", Set.of("therian:test/basic")));
        registry.register(skill("therian:test/basic", Set.of()));

        assertDoesNotThrow(registry::validate);
    }

    @Test
    void rejectsMissingPrerequisite() {
        SkillRegistry registry = new SkillRegistry();
        registry.register(skill("therian:test/advanced", Set.of("therian:test/missing")));

        IllegalArgumentException error = assertThrows(
                IllegalArgumentException.class, registry::validate);

        assertTrue(error.getMessage().contains("therian:test/missing"));
    }

    @Test
    void rejectsPrerequisiteCycles() {
        SkillRegistry registry = new SkillRegistry();
        registry.register(skill("therian:test/first", Set.of("therian:test/second")));
        registry.register(skill("therian:test/second", Set.of("therian:test/first")));

        IllegalArgumentException error = assertThrows(
                IllegalArgumentException.class, registry::validate);

        assertTrue(error.getMessage().contains("cycle"));
    }

    @Test
    void recognizesNativeSpearMaterialsAsTheirOwnWeaponFamily() {
        assertEquals(WeaponFamily.SPEAR, WeaponFamily.from(Material.WOODEN_SPEAR));
        assertEquals(WeaponFamily.SPEAR, WeaponFamily.from(Material.NETHERITE_SPEAR));
    }

    @Test
    void resolvesCustomWeaponFamilyIdsIncludingStaff() {
        assertEquals(WeaponFamily.STAFF, WeaponFamily.fromId("therian:staff"));
        assertEquals(WeaponFamily.SPEAR, WeaponFamily.fromId("therian:spear"));
    }

    @Test
    void customWeaponFamilyOverridesVanillaMaterialAndUnknownIdsFallBack() {
        assertEquals(WeaponFamily.STAFF, WeaponFamily.resolve(Material.BLAZE_ROD, "therian:staff"));
        assertEquals(WeaponFamily.SWORD, WeaponFamily.resolve(Material.IRON_SWORD, "therian:unknown"));
    }

    @Test
    void rejectsUnknownOrMissingCustomWeaponFamilyIds() {
        assertNull(WeaponFamily.fromId("therian:unknown"));
        assertNull(WeaponFamily.fromId(null));
    }

    @Test
    void classifiesBowAndCrossbowButNotGenericThrownItems() {
        assertEquals(WeaponFamily.BOW, WeaponFamily.from(Material.BOW));
        assertEquals(WeaponFamily.CROSSBOW, WeaponFamily.from(Material.CROSSBOW));
        assertNull(WeaponFamily.from(Material.SNOWBALL));
        assertNull(WeaponFamily.from(Material.ENDER_PEARL));
    }

    @Test
    void doesNotClassifyMiningToolsAsWeaponFamilies() {
        assertNull(WeaponFamily.from(Material.STONE_PICKAXE));
    }

    @Test
    void absentMaterialHasNoWeaponFamily() {
        assertNull(WeaponFamily.from(null));
    }

    private static SkillDefinition skill(String id, Set<String> prerequisites) {
        return new SkillDefinition(id, TrainingDiscipline.WARRIOR, SkillSource.GUILD,
                1, 0, 0, 0, prerequisites);
    }
}
