package net.therian.core.skills;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;

/** Human-readable requirements shown in the mentor inventory. */
final class SkillRequirementLore {
    private SkillRequirementLore() {
    }

    static List<String> lines(SkillDefinition skill) {
        Objects.requireNonNull(skill, "skill");
        List<String> lines = new ArrayList<>();
        lines.add("Уровень: " + skill.requiredLevel());
        if (skill.requiredStrength() > 0) {
            lines.add("Сила: " + skill.requiredStrength());
        }
        if (skill.requiredAgility() > 0) {
            lines.add("Ловкость: " + skill.requiredAgility());
        }
        if (skill.requiredIntelligence() > 0) {
            lines.add("Интеллект: " + skill.requiredIntelligence());
        }
        if (!skill.prerequisites().isEmpty()) {
            lines.add("Предварительно изучить:");
            skill.prerequisites().stream().sorted().map(id -> "• " + id).forEach(lines::add);
        }
        return List.copyOf(lines);
    }
}
