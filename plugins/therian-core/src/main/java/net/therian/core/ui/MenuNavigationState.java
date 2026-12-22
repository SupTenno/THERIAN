package net.therian.core.ui;

import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentMap;
import java.util.concurrent.atomic.AtomicLong;

/** Invalidates stale asynchronous menu loads when a newer navigation request starts. */
public final class MenuNavigationState {
    private final AtomicLong sequence = new AtomicLong();
    private final ConcurrentMap<UUID, Long> activeRequests = new ConcurrentHashMap<>();

    public long begin(UUID playerId) {
        if (playerId == null) {
            throw new IllegalArgumentException("playerId cannot be null");
        }
        long requestId = sequence.incrementAndGet();
        if (requestId == 0L) {
            requestId = sequence.incrementAndGet();
        }
        activeRequests.put(playerId, requestId);
        return requestId;
    }

    public boolean isCurrent(UUID playerId, long requestId) {
        return playerId != null && activeRequests.getOrDefault(playerId, Long.MIN_VALUE) == requestId;
    }

    public void invalidate(UUID playerId) {
        if (playerId != null) {
            activeRequests.remove(playerId);
        }
    }
}
