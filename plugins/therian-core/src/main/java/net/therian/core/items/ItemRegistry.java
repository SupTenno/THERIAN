package net.therian.core.items;

import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.Map;

/** Server-side catalogue keyed only by stable namespaced item IDs. */
public final class ItemRegistry {
    private final Map<String, ItemDefinition> definitions = new LinkedHashMap<>();

    public synchronized void register(ItemDefinition definition) {
        if (definition == null) {
            throw new IllegalArgumentException("Item definition cannot be null");
        }
        if (definitions.putIfAbsent(definition.id(), definition) != null) {
            throw new IllegalArgumentException("Duplicate item ID: " + definition.id());
        }
    }

    public synchronized ItemDefinition get(String id) {
        return id == null ? null : definitions.get(id);
    }

    public synchronized Collection<ItemDefinition> all() {
        return java.util.List.copyOf(definitions.values());
    }
}
