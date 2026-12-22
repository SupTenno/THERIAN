package net.therian.core.skills;

import java.util.HashMap;
import java.util.Map;

/**
 * Reserves one mastery award per player/weapon family while persistence is in
 * flight, and starts the cooldown only after that persistence succeeds.
 *
 * Session tokens prevent a late completion from an old connection from
 * clearing or confirming a reservation created by a newer connection.
 */
final class MasteryAwardGate {
    private final Map<String, Long> pending = new HashMap<>();
    private final Map<String, Long> lastSuccessfulAward = new HashMap<>();

    boolean tryBegin(String key, long session, long nowNanos, long cooldownNanos) {
        if (key == null || key.isBlank() || cooldownNanos < 0L) {
            throw new IllegalArgumentException("Invalid mastery award gate arguments");
        }
        if (pending.containsKey(key)) return false;

        Long previous = lastSuccessfulAward.get(key);
        if (previous != null && nowNanos - previous < cooldownNanos) return false;

        pending.put(key, session);
        return true;
    }

    /**
     * Completes only the reservation owned by this exact player session.
     * Failed writes release the reservation without starting a cooldown.
     */
    boolean complete(String key, long session, long nowNanos, long cooldownNanos, boolean persisted) {
        if (key == null || cooldownNanos < 0L) {
            throw new IllegalArgumentException("Invalid mastery award completion");
        }
        Long owner = pending.get(key);
        if (owner == null || owner != session) return false;

        pending.remove(key);
        if (persisted) lastSuccessfulAward.put(key, nowNanos);
        return true;
    }

    void clearPrefix(String prefix) {
        if (prefix == null) throw new IllegalArgumentException("prefix cannot be null");
        pending.keySet().removeIf(key -> key.startsWith(prefix));
        lastSuccessfulAward.keySet().removeIf(key -> key.startsWith(prefix));
    }
}
