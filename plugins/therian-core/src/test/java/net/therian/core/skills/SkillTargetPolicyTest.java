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
    }

    @Test
    void rejectsNullTargetKind() {
        assertFalse(SkillTargetPolicy.canTarget(null));
    }
}
