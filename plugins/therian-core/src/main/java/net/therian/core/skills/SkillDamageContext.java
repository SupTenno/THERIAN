package net.therian.core.skills;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.HashMap;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;

/**
 * Marks synchronous damage calls initiated by THERIAN skills so weapon mastery
 * does not treat them as ordinary weapon hits and the caller can observe the result.
 */
public final class SkillDamageContext {
    private static final ThreadLocal<Map<UUID, Deque<Scope>>> ACTIVE_ATTACKERS = new ThreadLocal<>();

    private SkillDamageContext() {}

    public static Scope begin(UUID attackerId) {
        return begin(attackerId, null);
    }

    public static Scope begin(UUID attackerId, UUID targetId) {
        Objects.requireNonNull(attackerId, "attackerId");
        Map<UUID, Deque<Scope>> active = ACTIVE_ATTACKERS.get();
        if (active == null) {
            active = new HashMap<>();
            ACTIVE_ATTACKERS.set(active);
        }
        Scope scope = new Scope(attackerId, targetId, Thread.currentThread());
        active.computeIfAbsent(attackerId, ignored -> new ArrayDeque<>()).addLast(scope);
        return scope;
    }

    public static boolean isActive(UUID attackerId) {
        if (attackerId == null) return false;
        Map<UUID, Deque<Scope>> active = ACTIVE_ATTACKERS.get();
        Deque<Scope> scopes = active == null ? null : active.get(attackerId);
        return scopes != null && !scopes.isEmpty();
    }

    /** Returns true only for the exact damage event opened by a THERIAN skill call. */
    public static boolean isSkillDamageEvent(UUID attackerId, UUID targetId, Object event) {
        if (attackerId == null || targetId == null || event == null) return false;
        Map<UUID, Deque<Scope>> active = ACTIVE_ATTACKERS.get();
        Deque<Scope> scopes = active == null ? null : active.get(attackerId);
        if (scopes == null) return false;

        var iterator = scopes.descendingIterator();
        while (iterator.hasNext()) {
            Scope scope = iterator.next();
            if (!scope.closed && targetId.equals(scope.targetId) && scope.damageEvent == event) {
                return true;
            }
        }
        return false;
    }

    static void observeDamageEvent(UUID attackerId, UUID targetId, Object event) {
        if (attackerId == null || targetId == null || event == null) return;
        Map<UUID, Deque<Scope>> active = ACTIVE_ATTACKERS.get();
        Deque<Scope> scopes = active == null ? null : active.get(attackerId);
        if (scopes == null) return;

        var iterator = scopes.descendingIterator();
        while (iterator.hasNext()) {
            Scope scope = iterator.next();
            if (targetId.equals(scope.targetId) && !scope.closed) {
                if (scope.damageEvent == null) scope.damageEvent = event;
                return;
            }
        }
    }

    static void recordDamageResult(UUID attackerId, UUID targetId, Object event, boolean applied) {
        if (attackerId == null || targetId == null || event == null) return;
        Map<UUID, Deque<Scope>> active = ACTIVE_ATTACKERS.get();
        Deque<Scope> scopes = active == null ? null : active.get(attackerId);
        if (scopes == null) return;

        // Prefer the innermost matching target, preserving nested skill casts.
        var iterator = scopes.descendingIterator();
        while (iterator.hasNext()) {
            Scope scope = iterator.next();
            if (targetId.equals(scope.targetId) && scope.damageEvent == event && !scope.closed) {
                scope.damageEventObserved = true;
                scope.damageApplied |= applied;
                return;
            }
        }
    }

    public static final class Scope implements AutoCloseable {
        private final UUID attackerId;
        private final UUID targetId;
        private final Thread ownerThread;
        private Object damageEvent;
        private boolean damageEventObserved;
        private boolean damageApplied;
        private boolean closed;

        private Scope(UUID attackerId, UUID targetId, Thread ownerThread) {
            this.attackerId = attackerId;
            this.targetId = targetId;
            this.ownerThread = ownerThread;
        }

        boolean wasDamageApplied() {
            return damageEventObserved && damageApplied;
        }

        @Override
        public void close() {
            if (closed) return;
            if (Thread.currentThread() != ownerThread) {
                throw new IllegalStateException("Skill damage context must close on its creating thread");
            }
            Map<UUID, Deque<Scope>> active = ACTIVE_ATTACKERS.get();
            Deque<Scope> scopes = active == null ? null : active.get(attackerId);
            if (scopes == null || !scopes.remove(this)) {
                throw new IllegalStateException("Skill damage context is no longer active");
            }
            closed = true;
            if (scopes.isEmpty()) active.remove(attackerId);
            if (active.isEmpty()) ACTIVE_ATTACKERS.remove();
        }
    }
}
