package net.therian.core.npc;

import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Immutable-at-read-time NPC catalogue keyed by permanent namespaced IDs. */
public final class NpcRegistry {
    private final Map<String, NpcDefinition> definitions = new LinkedHashMap<>();

    public NpcRegistry(Collection<NpcDefinition> definitions) {
        if (definitions == null) throw new IllegalArgumentException("NPC definitions cannot be null");
        for (NpcDefinition definition : definitions) register(definition);
    }

    private void register(NpcDefinition definition) {
        if (definition == null) throw new IllegalArgumentException("NPC definition cannot be null");
        if (definitions.putIfAbsent(definition.id(), definition) != null) {
            throw new IllegalArgumentException("Duplicate NPC ID: " + definition.id());
        }
    }

    public NpcDefinition get(String id) {
        return id == null ? null : definitions.get(id);
    }

    public List<NpcDefinition> all() {
        return List.copyOf(definitions.values());
    }
}
