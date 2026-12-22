package net.therian.core.skills;

import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import java.util.function.LongSupplier;

/** In-memory cooldowns measured with a monotonic clock; they intentionally do not survive restarts. */
final class SkillCooldowns {
    private final Map<String, Long> expiresAt = new HashMap<>();
    private final LongSupplier clock;

    SkillCooldowns() {
        this(System::nanoTime);
    }

    SkillCooldowns(LongSupplier clock) {
        if (clock == null) throw new IllegalArgumentException("clock cannot be null");
        this.clock = clock;
    }

    long remainingNanos(String key) {
        Long expiry = expiresAt.get(key);
        if (expiry == null) return 0L;

        long remaining = expiry - clock.getAsLong();
        if (remaining <= 0L) {
            expiresAt.remove(key);
            return 0L;
        }
        return remaining;
    }

    void start(String key, long durationNanos) {
        if (key == null || key.isBlank() || durationNanos <= 0L
                || durationNanos > TimeUnit.DAYS.toNanos(365)) {
            throw new IllegalArgumentException("Invalid cooldown key or duration");
        }
        expiresAt.put(key, clock.getAsLong() + durationNanos);
    }

    void clearPrefix(String prefix) {
        expiresAt.keySet().removeIf(key -> key.startsWith(prefix));
    }

    void clear() {
        expiresAt.clear();
    }
}
