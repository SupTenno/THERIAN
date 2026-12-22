package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class WeaponMasteryThrottleTest {
    private static final long INTERVAL = 1_000_000_000L;

    @Test
    void gainIntervalIsNotElapsedBeforeDeadline() {
        assertFalse(WeaponMasteryListener.gainIntervalElapsed(10_000L + INTERVAL - 1, 10_000L));
    }

    @Test
    void gainIntervalIsElapsedAtDeadline() {
        assertTrue(WeaponMasteryListener.gainIntervalElapsed(10_000L + INTERVAL, 10_000L));
    }

    @Test
    void gainIntervalIsElapsedAfterDeadline() {
        assertTrue(WeaponMasteryListener.gainIntervalElapsed(10_000L + INTERVAL + 1, 10_000L));
    }

    @Test
    void gainIntervalHandlesNanoTimeSignedWraparound() {
        long previous = Long.MAX_VALUE - 500_000_000L;
        long now = Long.MIN_VALUE + 499_999_998L;
        assertFalse(WeaponMasteryListener.gainIntervalElapsed(now, previous));

        now = Long.MIN_VALUE + 499_999_999L;
        assertTrue(WeaponMasteryListener.gainIntervalElapsed(now, previous));
    }
}
