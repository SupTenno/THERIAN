package net.therian.core.skills;

import java.util.Collection;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/** Main-thread registry enforcing at most one active summon per owner. */
final class SummonRegistry<T> {
    private final Map<UUID, T> byOwner = new HashMap<>();

    T get(UUID ownerId) {
        return byOwner.get(ownerId);
    }

    T replace(UUID ownerId, T summon) {
        if (ownerId == null || summon == null) {
            throw new IllegalArgumentException("Owner and summon are required");
        }
        return byOwner.put(ownerId, summon);
    }

    T remove(UUID ownerId) {
        return byOwner.remove(ownerId);
    }

    boolean removeEntity(T summon) {
        return byOwner.entrySet().removeIf(entry -> entry.getValue() == summon);
    }

    Collection<T> all() {
        return java.util.List.copyOf(byOwner.values());
    }

    void clear() {
        byOwner.clear();
    }

    int size() {
        return byOwner.size();
    }
}
