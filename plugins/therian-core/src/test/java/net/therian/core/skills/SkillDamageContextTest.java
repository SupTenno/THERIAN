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
