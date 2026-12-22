package net.therian.core.ui;

import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class MenuNavigationTrackerTest {
    @Test
    void newerNavigationInvalidatesAnOlderAsyncMenuRequest() {
        MenuNavigationTracker tracker = new MenuNavigationTracker();
        UUID playerId = UUID.randomUUID();

        long profileRequest = tracker.begin(playerId);
        assertTrue(tracker.isCurrent(playerId, profileRequest));

        long skillRequest = tracker.begin(playerId);
        assertTrue(skillRequest > profileRequest);
        assertFalse(tracker.isCurrent(playerId, profileRequest));
        assertTrue(tracker.isCurrent(playerId, skillRequest));
    }

    @Test
    void navigationForAnotherPlayerDoesNotInvalidateTheFirstPlayersRequest() {
        MenuNavigationTracker tracker = new MenuNavigationTracker();
        UUID firstPlayer = UUID.randomUUID();
        UUID secondPlayer = UUID.randomUUID();

        long firstRequest = tracker.begin(firstPlayer);
        tracker.begin(secondPlayer);

        assertTrue(tracker.isCurrent(firstPlayer, firstRequest));
    }

    @Test
    void forgettingPlayerInvalidatesOutstandingRequests() {
        MenuNavigationTracker tracker = new MenuNavigationTracker();
        UUID playerId = UUID.randomUUID();
        long request = tracker.begin(playerId);

        tracker.forget(playerId);

        assertFalse(tracker.isCurrent(playerId, request));
    }

    @Test
    void rejectsNullPlayerIds() {
        MenuNavigationTracker tracker = new MenuNavigationTracker();
        assertThrows(IllegalArgumentException.class, () -> tracker.begin(null));
        assertFalse(tracker.isCurrent(null, 1L));
    }
}
