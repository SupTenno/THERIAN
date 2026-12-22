package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class SkillCombatCooldownTest {
    @Test
    void cooldownIsActiveBeforeItsDeadline() {
        assertTrue(SkillCombatService.isCoolingDown(100L, 200L));
    }

    @Test
    void cooldownExpiresAtItsDeadline() {
        assertFalse(SkillCombatService.isCoolingDown(200L, 200L));
        assertFalse(SkillCombatService.isCoolingDown(201L, 200L));
    }

    @Test
    void monotonicComparisonSurvivesNanoTimeWraparound() {
        long nowBeforeWrap = Long.MAX_VALUE - 5L;
        long deadlineAfterWrap = Long.MIN_VALUE + 5L;
        assertTrue(SkillCombatService.isCoolingDown(nowBeforeWrap, deadlineAfterWrap));

        long nowAfterDeadline = Long.MIN_VALUE + 6L;
        assertFalse(SkillCombatService.isCoolingDown(nowAfterDeadline, deadlineAfterWrap));
    }
}
