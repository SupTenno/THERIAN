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
        if (skills.putIfAbsent(definition.id(), definition) != null)
            throw new IllegalArgumentException("Duplicate skill ID: " + definition.id());
        for (String prerequisite : definition.prerequisites()) {
            if (prerequisite.equals(definition.id())) throw new IllegalArgumentException("Self prerequisite");
        }
    }

    public SkillDefinition get(String id) { return skills.get(id); }
    public Collection<SkillDefinition> all() { return java.util.List.copyOf(skills.values()); }
    public Collection<SkillDefinition> forDiscipline(TrainingDiscipline discipline) {
        return skills.values().stream().filter(s -> s.discipline() == discipline
                && s.source() == SkillSource.GUILD).toList();
    }
}
