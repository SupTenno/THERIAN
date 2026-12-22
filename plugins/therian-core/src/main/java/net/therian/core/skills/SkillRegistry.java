package net.therian.core.skills;

import java.util.Collection;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;

/** Central validated skill catalogue. Content will move to data files after the first balance pass. */
public final class SkillRegistry {
    private final Map<String, SkillDefinition> skills = new LinkedHashMap<>();

    public SkillRegistry() {
        register(new SkillDefinition("therian:warrior/power_strike", TrainingDiscipline.WARRIOR,
                SkillSource.GUILD, 3, 0, 8, 0, Set.of()));
        register(new SkillDefinition("therian:archer/aimed_shot", TrainingDiscipline.ARCHER,
                SkillSource.GUILD, 3, 8, 0, 0, Set.of()));
        register(new SkillDefinition("therian:assassin/quick_cut", TrainingDiscipline.ASSASSIN,
                SkillSource.GUILD, 3, 8, 0, 0, Set.of()));
        register(new SkillDefinition("therian:mage/arcane_bolt", TrainingDiscipline.MAGE,
                SkillSource.GUILD, 3, 0, 0, 8, Set.of()));
        register(new SkillDefinition("therian:summoner/wolf_call", TrainingDiscipline.SUMMONER,
                SkillSource.SCROLL, 8, 0, 0, 12, Set.of()));
        validate();
    }

    public void register(SkillDefinition definition) {
        if (definition == null) throw new IllegalArgumentException("Skill definition cannot be null");
        if (skills.putIfAbsent(definition.id(), definition) != null)
            throw new IllegalArgumentException("Duplicate skill ID: " + definition.id());
    }

    /**
     * Validates references after the complete catalogue has been registered.
     * This is deliberately separate from register so definitions may refer to
     * skills that are declared later in the same catalogue.
     */
    public void validate() {
        Map<String, VisitState> states = new HashMap<>();
        for (String skillId : skills.keySet()) {
            visit(skillId, states);
        }
    }

    private void visit(String skillId, Map<String, VisitState> states) {
        VisitState state = states.get(skillId);
        if (state == VisitState.VISITING) {
            throw new IllegalArgumentException("Skill prerequisite cycle detected at: " + skillId);
        }
        if (state == VisitState.VISITED) return;

        SkillDefinition skill = skills.get(skillId);
        if (skill == null) {
            throw new IllegalArgumentException("Unknown skill prerequisite: " + skillId);
        }

        states.put(skillId, VisitState.VISITING);
        for (String prerequisite : skill.prerequisites()) {
            if (!skills.containsKey(prerequisite)) {
                throw new IllegalArgumentException("Skill " + skillId
                        + " references missing prerequisite: " + prerequisite);
            }
            visit(prerequisite, states);
        }
        states.put(skillId, VisitState.VISITED);
    }

    public SkillDefinition get(String id) { return skills.get(id); }
    public Collection<SkillDefinition> all() { return java.util.List.copyOf(skills.values()); }
    public Collection<SkillDefinition> forDiscipline(TrainingDiscipline discipline) {
        return skills.values().stream().filter(s -> s.discipline() == discipline
                && s.source() == SkillSource.GUILD).toList();
    }

    private enum VisitState {
        VISITING, VISITED
    }
}
