package net.therian.core.skills;

import java.util.ArrayDeque;
import java.util.Collection;
import java.util.Deque;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;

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
    }

    public void register(SkillDefinition definition) {
        if (definition == null) {
            throw new IllegalArgumentException("Skill definition cannot be null");
        }
        registerAll(List.of(definition));
    }

    /**
     * Registers a group atomically. Prerequisites may refer to definitions in
     * the same batch, so file/catalogue order does not affect validity.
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

        validateAcyclic(candidate);
        skills.putAll(candidate);
    }

    private static void validateAcyclic(Map<String, SkillDefinition> definitions) {
        Map<String, VisitState> states = new LinkedHashMap<>();
        Deque<TraversalFrame> stack = new ArrayDeque<>();

        for (String id : definitions.keySet()) {
            if (states.get(id) == VisitState.COMPLETE) {
                continue;
            }

            states.put(id, VisitState.VISITING);
            stack.push(frameFor(id, definitions));
            while (!stack.isEmpty()) {
                TraversalFrame frame = stack.peek();
                if (!frame.prerequisites().hasNext()) {
                    states.put(frame.skillId(), VisitState.COMPLETE);
                    stack.pop();
                    continue;
                }

                String prerequisite = frame.prerequisites().next();
                VisitState state = states.get(prerequisite);
                if (state == VisitState.VISITING) {
                    throw new IllegalArgumentException(
                            "Cyclic skill prerequisite dependency: " + cyclePath(stack, prerequisite));
                }
                if (state == VisitState.COMPLETE) {
                    continue;
                }

                states.put(prerequisite, VisitState.VISITING);
                stack.push(frameFor(prerequisite, definitions));
            }
        }
    }

    private static TraversalFrame frameFor(String skillId, Map<String, SkillDefinition> definitions) {
        return new TraversalFrame(skillId, new TreeSet<>(definitions.get(skillId).prerequisites()).iterator());
    }

    private static String cyclePath(Deque<TraversalFrame> stack, String repeatedId) {
        StringBuilder path = new StringBuilder();
        boolean include = false;
        for (var iterator = stack.descendingIterator(); iterator.hasNext();) {
            String id = iterator.next().skillId();
            if (id.equals(repeatedId)) {
                include = true;
            }
            if (include) {
                if (!path.isEmpty()) path.append(" -> ");
                path.append(id);
            }
        }
        if (!path.isEmpty()) path.append(" -> ");
        return path.append(repeatedId).toString();
    }

    private enum VisitState {
        VISITING,
        COMPLETE
    }

    private record TraversalFrame(String skillId, Iterator<String> prerequisites) {}

    public SkillDefinition get(String id) { return skills.get(id); }
    public Collection<SkillDefinition> all() { return List.copyOf(skills.values()); }
    public Collection<SkillDefinition> forDiscipline(TrainingDiscipline discipline) {
        return skills.values().stream().filter(s -> s.discipline() == discipline
                && s.source() == SkillSource.GUILD).toList();
    }
}
