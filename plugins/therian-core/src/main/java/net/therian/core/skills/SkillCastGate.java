package net.therian.core.skills;

import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentMap;

/**
 * Prevents duplicate asynchronous profile reads for the same pending skill cast.
 * Tokens ensure an old callback cannot clear a newer request after a quit/rejoin.
 */
final class SkillCastGate {
    private final ConcurrentMap<String, Object> pending = new ConcurrentHashMap<>();

    Object begin(String key) {
        if (key == null || key.isBlank()) throw new IllegalArgumentException("Cast key is required");
        Object token = new Object();
        return pending.putIfAbsent(key, token) == null ? token : null;
    }

    void complete(String key, Object token) {
        if (key != null && token != null) pending.remove(key, token);
    }

    void removePlayer(UUID playerId) {
        if (playerId == null) return;
        String prefix = playerId + ":";
        pending.keySet().removeIf(key -> key.startsWith(prefix));
    }

    void clear() {
        pending.clear();
    }
}
