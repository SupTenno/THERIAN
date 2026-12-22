package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import java.util.concurrent.atomic.AtomicLong;

import static org.junit.jupiter.api.Assertions.*;

class SkillCooldownsTest {
    @Test
    void measuresCooldownUsingMonotonicElapsedTime() {
        AtomicLong clock = new AtomicLong(10_000L);
        SkillCooldowns cooldowns = new SkillCooldowns(clock::get);

        cooldowns.start("player:skill", 5_000L);

        assertEquals(5_000L, cooldowns.remainingNanos("player:skill"));
        clock.addAndGet(2_000L);
        assertEquals(3_000L, cooldowns.remainingNanos("player:skill"));
        clock.addAndGet(3_000L);
        assertEquals(0L, cooldowns.remainingNanos("player:skill"));
    }

    @Test
    void keepsCooldownsIndependentAndClearsOnlyRequestedPlayer() {
        AtomicLong clock = new AtomicLong();
        SkillCooldowns cooldowns = new SkillCooldowns(clock::get);
        cooldowns.start("first:skill-a", 5_000L);
        cooldowns.start("second:skill-a", 7_000L);

        cooldowns.clearPrefix("first:");

        assertEquals(0L, cooldowns.remainingNanos("first:skill-a"));
        assertEquals(7_000L, cooldowns.remainingNanos("second:skill-a"));
    }

    @Test
    void rejectsInvalidCooldownDuration() {
        SkillCooldowns cooldowns = new SkillCooldowns(() -> 0L);

        assertThrows(IllegalArgumentException.class, () -> cooldowns.start("player:skill", 0L));
        assertThrows(IllegalArgumentException.class, () -> cooldowns.start(" ", 1L));
    }
}
