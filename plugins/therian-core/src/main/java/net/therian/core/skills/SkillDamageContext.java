package net.therian.core.skills;

import java.util.HashMap;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;

/**
 * Marks synchronous damage calls initiated by THERIAN skills so weapon mastery
 * does not treat them as ordinary weapon hits.
 */
public final class SkillDamageContext {
    private static final ThreadLocal<Map<UUID, Integer>> ACTIVE_ATTACKERS = new ThreadLocal<>();

    private SkillDamageContext() {}

    public static Scope begin(UUID attackerId) {
        Objects.requireNonNull(attackerId, "attackerId");
        Map<UUID, Integer> active = ACTIVE_ATTACKERS.get();
        if (active == null) {
            active = new HashMap<>();
            ACTIVE_ATTACKERS.set(active);
        }
        active.merge(attackerId, 1, Integer::sum);
        return new Scope(attackerId, Thread.currentThread());
    }

    public static boolean isActive(UUID attackerId) {
        if (attackerId == null) return false;
        Map<UUID, Integer> active = ACTIVE_ATTACKERS.get();
        return active != null && active.containsKey(attackerId);
    }

    public static final class Scope implements AutoCloseable {
        private final UUID attackerId;
        private final Thread ownerThread;
        private boolean closed;

        private Scope(UUID attackerId, Thread ownerThread) {
            this.attackerId = attackerId;
            this.ownerThread = ownerThread;
        }

        @Override
        public void close() {
            if (closed) return;
            if (Thread.currentThread() != ownerThread) {
                throw new IllegalStateException("Skill damage context must close on its creating thread");
            }
            closed = true;
            Map<UUID, Integer> active = ACTIVE_ATTACKERS.get();
            int depth = active.getOrDefault(attackerId, 0);
            if (depth <= 1) active.remove(attackerId);
            else active.put(attackerId, depth - 1);
            if (active.isEmpty()) ACTIVE_ATTACKERS.remove();
        }
    }
}
