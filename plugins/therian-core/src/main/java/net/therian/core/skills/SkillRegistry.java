package net.therian.core.skills;

import java.util.Collection;
import java.util.LinkedHashMap;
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
        if (skills.containsKey(definition.id())) {
            throw new IllegalArgumentException("Duplicate skill ID: " + definition.id());
        }
        for (String prerequisite : definition.prerequisites()) {
            if (!skills.containsKey(prerequisite)) {
                throw new IllegalArgumentException("Unknown prerequisite " + prerequisite
                        + " for skill " + definition.id()
                        + ". Register prerequisite skills before dependent skills.");
            }
        }
        skills.put(definition.id(), definition);
    }

    public SkillDefinition get(String id) { return skills.get(id); }
    public Collection<SkillDefinition> all() { return java.util.List.copyOf(skills.values()); }
    public Collection<SkillDefinition> forDiscipline(TrainingDiscipline discipline) {
        return skills.values().stream().filter(s -> s.discipline() == discipline
                && s.source() == SkillSource.GUILD).toList();
    }
}
