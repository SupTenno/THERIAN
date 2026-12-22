package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class SkillTargetPolicyTest {
    @Test
    void allowsOnlyHostileMobsInTheCurrentPvePrototype() {
        assertTrue(SkillTargetPolicy.canTarget(SkillTargetPolicy.TargetKind.HOSTILE_MOB));

        assertFalse(SkillTargetPolicy.canTarget(SkillTargetPolicy.TargetKind.NEUTRAL_MOB));
        assertFalse(SkillTargetPolicy.canTarget(SkillTargetPolicy.TargetKind.PLAYER));
        assertFalse(SkillTargetPolicy.canTarget(SkillTargetPolicy.TargetKind.NPC));
        assertFalse(SkillTargetPolicy.canTarget(SkillTargetPolicy.TargetKind.PET_OR_SUMMON));
        assertFalse(SkillTargetPolicy.canTarget(SkillTargetPolicy.TargetKind.PROTECTED));
        assertFalse(SkillTargetPolicy.canTarget(SkillTargetPolicy.TargetKind.UNKNOWN));
        assertFalse(SkillTargetPolicy.canTarget(null));
    }

    @Test
    void classifiesOverlappingFlagsInSafePrecedenceOrder() {
        assertEquals(SkillTargetPolicy.TargetKind.PLAYER,
                SkillTargetPolicy.classify(true, true, true, true, true));
        assertEquals(SkillTargetPolicy.TargetKind.NPC,
                SkillTargetPolicy.classify(false, true, true, true, true));
        assertEquals(SkillTargetPolicy.TargetKind.PROTECTED,
                SkillTargetPolicy.classify(false, false, true, true, true));
        assertEquals(SkillTargetPolicy.TargetKind.PET_OR_SUMMON,
                SkillTargetPolicy.classify(false, false, false, true, true));
        assertEquals(SkillTargetPolicy.TargetKind.HOSTILE_MOB,
                SkillTargetPolicy.classify(false, false, false, false, true));
        assertEquals(SkillTargetPolicy.TargetKind.NEUTRAL_MOB,
                SkillTargetPolicy.classify(false, false, false, false, false));
    }
}
