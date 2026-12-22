package net.therian.core.skills;

import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Central validated skill catalogue. Content will move to data files after the first balance pass. */
public final class SkillRegistry {
    private final Map<String, SkillDefinition> skills = new LinkedHashMap<>();

    public SkillRegistry() {
        register(new SkillDefinition("therian:warrior/power_strike", TrainingDiscipline.WARRIOR,
                SkillSource.GUILD, 3, 0, 8, 0, java.util.Set.of()));
        register(new SkillDefinition("therian:archer/aimed_shot", TrainingDiscipline.ARCHER,
                SkillSource.GUILD, 3, 8, 0, 0, java.util.Set.of()));
        register(new SkillDefinition("therian:assassin/quick_cut", TrainingDiscipline.ASSASSIN,
                SkillSource.GUILD, 3, 8, 0, 0, java.util.Set.of()));
        register(new SkillDefinition("therian:mage/arcane_bolt", TrainingDiscipline.MAGE,
                SkillSource.GUILD, 3, 0, 0, 8, java.util.Set.of()));
        register(new SkillDefinition("therian:summoner/wolf_call", TrainingDiscipline.SUMMONER,
                SkillSource.SCROLL, 8, 0, 0, 12, java.util.Set.of()));
    }

    public void register(SkillDefinition definition) {
        if (definition == null) {
            throw new IllegalArgumentException("Skill definition cannot be null");
        }
        registerAll(java.util.Collections.singletonList(definition));
    }

    /**
     * Registers a group atomically, allowing definitions to refer to other
     * definitions in the same group regardless of input order.
     */
    public void registerAll(Collection<SkillDefinition> definitions) {
        if (definitions == null) {
            throw new IllegalArgumentException("Skill definitions cannot be null");
        }

        Map<String, SkillDefinition> candidate = new LinkedHashMap<>(skills);
        for (SkillDefinition definition : definitions) {
            if (definition == null) {
                throw new IllegalArgumentException("Skill definition cannot be null");
            }
            if (candidate.putIfAbsent(definition.id(), definition) != null) {
                throw new IllegalArgumentException("Duplicate skill ID: " + definition.id());
            }
        }

        for (SkillDefinition definition : candidate.values()) {
            for (String prerequisite : definition.prerequisites()) {
                if (!candidate.containsKey(prerequisite)) {
                    throw new IllegalArgumentException("Unknown prerequisite " + prerequisite
                            + " for skill " + definition.id());
                }
            }
        }

        Map<String, Integer> visitStates = new LinkedHashMap<>();
        for (String id : candidate.keySet()) {
            visitPrerequisites(id, candidate, visitStates);
        }

        skills.putAll(candidate);
    }

    private static void visitPrerequisites(
            String id, Map<String, SkillDefinition> definitions, Map<String, Integer> states) {
        int state = states.getOrDefault(id, 0);
        if (state == 1) {
            throw new IllegalArgumentException("Cyclic skill prerequisite dependency at " + id);
        }
        if (state == 2) return;

        states.put(id, 1);
        for (String prerequisite : definitions.get(id).prerequisites()) {
            visitPrerequisites(prerequisite, definitions, states);
        }
        states.put(id, 2);
    }

    public SkillDefinition get(String id) { return skills.get(id); }
    public Collection<SkillDefinition> all() { return List.copyOf(skills.values()); }
    public Collection<SkillDefinition> forDiscipline(TrainingDiscipline discipline) {
        return skills.values().stream().filter(s -> s.discipline() == discipline
                && s.source() == SkillSource.GUILD).toList();
    }
}
