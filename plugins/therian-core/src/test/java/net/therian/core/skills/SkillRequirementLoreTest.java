package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;

class SkillRequirementLoreTest {
    @Test
    void showsEveryNonZeroStatRequirementAndSortedPrerequisites() {
        SkillDefinition skill = new SkillDefinition(
                "therian:warrior/advanced_strike",
                TrainingDiscipline.WARRIOR,
                SkillSource.GUILD,
                7,
                12,
                9,
                15,
                Set.of("therian:warrior/second", "therian:warrior/first"));

        assertEquals(List.of(
                "Уровень: 7",
                "Сила: 9",
                "Ловкость: 12",
                "Интеллект: 15",
                "Предварительно изучить:",
                "• therian:warrior/first",
                "• therian:warrior/second"), SkillRequirementLore.lines(skill));
    }

    @Test
    void hidesUnneededStatsAndPrerequisiteSection() {
        SkillDefinition skill = new SkillDefinition(
                "therian:archer/basic_shot",
                TrainingDiscipline.ARCHER,
                SkillSource.GUILD,
                3,
                0,
                0,
                0,
                Set.of());

        assertEquals(List.of("Уровень: 3"), SkillRequirementLore.lines(skill));
    }
}
