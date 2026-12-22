package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class SkillDamageContextTest {
    @Test
    void contextIsActiveOnlyInsideItsScope() {
        UUID attacker = UUID.randomUUID();

        assertFalse(SkillDamageContext.isActive(attacker));
        try (SkillDamageContext.Scope ignored = SkillDamageContext.begin(attacker)) {
            assertTrue(SkillDamageContext.isActive(attacker));
        }
        assertFalse(SkillDamageContext.isActive(attacker));
    }

    @Test
    void nestedScopesRemainActiveUntilTheLastScopeCloses() {
        UUID attacker = UUID.randomUUID();

        try (SkillDamageContext.Scope outer = SkillDamageContext.begin(attacker)) {
            try (SkillDamageContext.Scope inner = SkillDamageContext.begin(attacker)) {
                assertTrue(SkillDamageContext.isActive(attacker));
            }
            assertTrue(SkillDamageContext.isActive(attacker));
        }
        assertFalse(SkillDamageContext.isActive(attacker));
    }

    @Test
    void contextIsClearedWhenDamageCallThrows() {
        UUID attacker = UUID.randomUUID();

        assertThrows(IllegalStateException.class, () -> {
            try (SkillDamageContext.Scope ignored = SkillDamageContext.begin(attacker)) {
                throw new IllegalStateException("simulated damage failure");
            }
        });
        assertFalse(SkillDamageContext.isActive(attacker));
    }

    @Test
    void onlyTheObservedDamageEventCanConfirmTheSkill() {
        UUID attacker = UUID.randomUUID();
        UUID target = UUID.randomUUID();
        Object expectedEvent = new Object();
        Object nestedEvent = new Object();

        try (SkillDamageContext.Scope context = SkillDamageContext.begin(attacker, target)) {
            assertFalse(context.wasDamageApplied());
            SkillDamageContext.observeDamageEvent(attacker, target, expectedEvent);
            SkillDamageContext.recordDamageResult(attacker, target, nestedEvent, true);
            assertFalse(context.wasDamageApplied());

            SkillDamageContext.recordDamageResult(attacker, target, expectedEvent, false);
            assertFalse(context.wasDamageApplied());

            Object duplicateEvent = new Object();
            SkillDamageContext.observeDamageEvent(attacker, target, duplicateEvent);
            SkillDamageContext.recordDamageResult(attacker, target, duplicateEvent, true);
            assertFalse(context.wasDamageApplied(),
                    "A scope must keep the first event associated with its damage call");
        }
    }

    @Test
    void acceptedDamageEventConfirmsOnlyItsMatchingScope() {
        UUID attacker = UUID.randomUUID();
        UUID target = UUID.randomUUID();
        Object event = new Object();

        try (SkillDamageContext.Scope context = SkillDamageContext.begin(attacker, target)) {
            SkillDamageContext.observeDamageEvent(attacker, target, event);
            SkillDamageContext.recordDamageResult(attacker, target, event, true);
            assertTrue(context.wasDamageApplied());
        }
    }

    @Test
    void nestedDamageScopesTrackTheirOwnEventInstances() {
        UUID attacker = UUID.randomUUID();
        UUID target = UUID.randomUUID();
        Object outerEvent = new Object();
        Object innerEvent = new Object();

        try (SkillDamageContext.Scope outer = SkillDamageContext.begin(attacker, target)) {
            SkillDamageContext.observeDamageEvent(attacker, target, outerEvent);
            try (SkillDamageContext.Scope inner = SkillDamageContext.begin(attacker, target)) {
                SkillDamageContext.observeDamageEvent(attacker, target, innerEvent);
                SkillDamageContext.recordDamageResult(attacker, target, innerEvent, true);
                assertTrue(inner.wasDamageApplied());
                assertFalse(outer.wasDamageApplied());
            }
            SkillDamageContext.recordDamageResult(attacker, target, outerEvent, true);
            assertTrue(outer.wasDamageApplied());
        }
    }

    @Test
    void rejectedDamageDoesNotMarkScopeAsSuccessful() {
        UUID attacker = UUID.randomUUID();
        UUID target = UUID.randomUUID();
        Object event = new Object();

        try (SkillDamageContext.Scope context = SkillDamageContext.begin(attacker, target)) {
            SkillDamageContext.observeDamageEvent(attacker, target, event);
            SkillDamageContext.recordDamageResult(attacker, target, event, false);
            assertFalse(context.wasDamageApplied());
        }
    }

    @Test
    void onlyTheExactObservedDamageEventIsMarkedAsSkillDamage() {
        UUID attacker = UUID.randomUUID();
        UUID target = UUID.randomUUID();
        UUID otherTarget = UUID.randomUUID();
        Object skillEvent = new Object();
        Object unrelatedEvent = new Object();

        try (SkillDamageContext.Scope ignored = SkillDamageContext.begin(attacker, target)) {
            SkillDamageContext.observeDamageEvent(attacker, target, skillEvent);

            assertTrue(SkillDamageContext.isSkillDamageEvent(attacker, target, skillEvent));
            assertFalse(SkillDamageContext.isSkillDamageEvent(attacker, target, unrelatedEvent));
            assertFalse(SkillDamageContext.isSkillDamageEvent(attacker, otherTarget, skillEvent));
            assertFalse(SkillDamageContext.isSkillDamageEvent(UUID.randomUUID(), target, skillEvent));
        }

        assertFalse(SkillDamageContext.isSkillDamageEvent(attacker, target, skillEvent));
    }

    @Test
    void contextIsIsolatedBetweenAttackers() {
        UUID first = UUID.randomUUID();
        UUID second = UUID.randomUUID();

        try (SkillDamageContext.Scope ignored = SkillDamageContext.begin(first)) {
            assertTrue(SkillDamageContext.isActive(first));
            assertFalse(SkillDamageContext.isActive(second));
        }
    }

    @Test
    void nullAttackerIsNeverActive() {
        assertFalse(SkillDamageContext.isActive(null));
        assertThrows(NullPointerException.class, () -> SkillDamageContext.begin(null));
    }
}
