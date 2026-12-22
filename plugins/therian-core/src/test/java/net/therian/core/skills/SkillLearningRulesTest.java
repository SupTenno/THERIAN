package net.therian.core.skills;

import net.therian.core.profile.PlayerProfile;
import org.junit.jupiter.api.Test;

import java.util.Set;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class SkillLearningRulesTest {
    private PlayerProfile profile() {
        return new PlayerProfile(UUID.randomUUID(), "Tester", 10, 0, 12, 8, 15, 7);
    }

    @Test
    void mentorOnlyTeachesItsOwnDiscipline() {
        var skill = new SkillDefinition("therian:warrior/power_strike", TrainingDiscipline.WARRIOR,
                SkillSource.GUILD, 5, 5, 10, 0, Set.of());
        assertTrue(SkillLearningRules.canLearnFromMentor(profile(), skill, TrainingDiscipline.WARRIOR, Set.of()));
        assertFalse(SkillLearningRules.canLearnFromMentor(profile(), skill, TrainingDiscipline.ARCHER, Set.of()));
    }

    @Test
    void weaponChoiceIsNotPartOfDisciplineRules() {
        var skill = new SkillDefinition("therian:archer/aimed_shot", TrainingDiscipline.ARCHER,
                SkillSource.GUILD, 1, 0, 0, 0, Set.of());
        assertTrue(SkillLearningRules.meetsRequirements(profile(), skill, Set.of()));
    }

    @Test
    void scrollRequiresItemAndPrerequisites() {
        var skill = new SkillDefinition("therian:warrior/whirlwind", TrainingDiscipline.WARRIOR,
                SkillSource.SCROLL, 8, 10, 10, 0, Set.of("therian:warrior/power_strike"));
        assertFalse(SkillLearningRules.canLearnFromScroll(profile(), skill, true, Set.of()));
        assertTrue(SkillLearningRules.canLearnFromScroll(profile(), skill, true,
                Set.of("therian:warrior/power_strike")));
        assertFalse(SkillLearningRules.canLearnFromScroll(profile(), skill, false,
                Set.of("therian:warrior/power_strike")));
    }

    @Test
    void statRequirementsAreEnforced() {
        var skill = new SkillDefinition("therian:warrior/heavy_cleave", TrainingDiscipline.WARRIOR,
                SkillSource.GUILD, 1, 0, 99, 0, Set.of());
        assertFalse(SkillLearningRules.meetsRequirements(profile(), skill, Set.of()));
    }

    @Test
    void alreadyLearnedSkillCannotBeLearnedAgain() {
        var skill = new SkillDefinition("therian:mage/arcane_bolt", TrainingDiscipline.MAGE,
                SkillSource.SCROLL, 1, 0, 0, 0, Set.of());
        Set<String> learned = Set.of(skill.id());
        assertFalse(SkillLearningRules.meetsRequirements(profile(), skill, learned));
        assertFalse(SkillLearningRules.canLearnFromScroll(profile(), skill, true, learned));
    }

    @Test
    void nullMentorCannotTeach() {
        var skill = new SkillDefinition("therian:warrior/power_strike", TrainingDiscipline.WARRIOR,
                SkillSource.GUILD, 1, 0, 0, 0, Set.of());
        assertFalse(SkillLearningRules.canLearnFromMentor(profile(), skill, null, Set.of()));
    }
}
