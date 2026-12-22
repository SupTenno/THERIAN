package net.therian.core.skills;

import java.util.Objects;
import java.util.Set;

/** Immutable definition of a learnable technique. */
public record SkillDefinition(
        String id, TrainingDiscipline discipline, SkillSource source,
        int requiredLevel, int requiredAgility, int requiredStrength,
        int requiredIntelligence, Set<String> prerequisites
) {
    public SkillDefinition {
        if (id == null || !id.matches("[a-z0-9_.-]+:[a-z0-9_./-]+"))
            throw new IllegalArgumentException("Skill id must be namespaced");
        Objects.requireNonNull(discipline, "discipline");
        Objects.requireNonNull(source, "source");
        if (requiredLevel < 1 || requiredAgility < 0 || requiredStrength < 0 || requiredIntelligence < 0)
            throw new IllegalArgumentException("Requirements cannot be negative");
        prerequisites = Set.copyOf(Objects.requireNonNull(prerequisites, "prerequisites"));
        for (String prerequisite : prerequisites) {
            if (prerequisite == null || !prerequisite.matches("[a-z0-9_.-]+:[a-z0-9_./-]+"))
                throw new IllegalArgumentException("Prerequisite IDs must be namespaced");
        }
        if (prerequisites.contains(id)) throw new IllegalArgumentException("A skill cannot require itself");
    }
}
