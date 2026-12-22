package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class CombatTargetPolicyTest {
    @Test
    void hostileMobsAreTheOnlyAllowedSkillTargets() {
        assertTrue(CombatTargetPolicy.canBeSkillTarget(CombatTargetPolicy.Category.HOSTILE_MOB));
        assertFalse(CombatTargetPolicy.canBeSkillTarget(CombatTargetPolicy.Category.PLAYER));
        assertFalse(CombatTargetPolicy.canBeSkillTarget(CombatTargetPolicy.Category.TAMEABLE));
        assertFalse(CombatTargetPolicy.canBeSkillTarget(CombatTargetPolicy.Category.PASSIVE_OR_NEUTRAL));
        assertFalse(CombatTargetPolicy.canBeSkillTarget(CombatTargetPolicy.Category.NON_LIVING));
        assertFalse(CombatTargetPolicy.canBeSkillTarget(CombatTargetPolicy.Category.UNKNOWN));
        assertFalse(CombatTargetPolicy.canBeSkillTarget(null));
    }

    @Test
    void masteryIsGrantedOnlyForHostileMobs() {
        assertTrue(CombatTargetPolicy.canGrantWeaponMastery(CombatTargetPolicy.Category.HOSTILE_MOB));
        for (CombatTargetPolicy.Category category : CombatTargetPolicy.Category.values()) {
            if (category != CombatTargetPolicy.Category.HOSTILE_MOB) {
                assertFalse(CombatTargetPolicy.canGrantWeaponMastery(category), category.name());
            }
        }
        assertFalse(CombatTargetPolicy.canGrantWeaponMastery(null));
    }
}
