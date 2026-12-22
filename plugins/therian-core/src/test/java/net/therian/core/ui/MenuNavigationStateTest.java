package net.therian.core.ui;

import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class MenuNavigationStateTest {

    @Test
    void newerNavigationRequestInvalidatesOlderAsyncCallback() {
        MenuNavigationState state = new MenuNavigationState();
        UUID playerId = UUID.randomUUID();

        long first = state.begin(playerId);
        assertTrue(state.isCurrent(playerId, first));

        long second = state.begin(playerId);
        assertNotEquals(first, second);
        assertFalse(state.isCurrent(playerId, first));
        assertTrue(state.isCurrent(playerId, second));
    }

    @Test
    void quitInvalidatesOutstandingRequestWithoutReusingItsToken() {
        MenuNavigationState state = new MenuNavigationState();
        UUID playerId = UUID.randomUUID();

        long beforeQuit = state.begin(playerId);
        state.invalidate(playerId);
        assertFalse(state.isCurrent(playerId, beforeQuit));

        long afterReconnect = state.begin(playerId);
        assertNotEquals(beforeQuit, afterReconnect);
        assertTrue(state.isCurrent(playerId, afterReconnect));
    }

    @Test
    void closingMenuInvalidatesPendingAsyncNavigation() {
        MenuNavigationState state = new MenuNavigationState();
        UUID playerId = UUID.randomUUID();

        long pendingRequest = state.begin(playerId);
        assertTrue(state.isCurrent(playerId, pendingRequest));

        state.invalidate(playerId);

        assertFalse(state.isCurrent(playerId, pendingRequest));
        long nextRequest = state.begin(playerId);
        assertNotEquals(pendingRequest, nextRequest);
        assertTrue(state.isCurrent(playerId, nextRequest));
    }

    @Test
    void newerNavigationInvalidatesInFlightAttributeRefresh() {
        MenuNavigationState state = new MenuNavigationState();
        UUID playerId = UUID.randomUUID();

        long profileRequest = state.begin(playerId);
        long allocationRequest = state.begin(playerId);

        assertFalse(state.isCurrent(playerId, profileRequest));
        assertTrue(state.isCurrent(playerId, allocationRequest));

        long laterNavigation = state.begin(playerId);
        assertFalse(state.isCurrent(playerId, allocationRequest));
        assertTrue(state.isCurrent(playerId, laterNavigation));
    }

    @Test
    void rejectsNullPlayerId() {
        MenuNavigationState state = new MenuNavigationState();
        org.junit.jupiter.api.Assertions.assertThrows(
                IllegalArgumentException.class, () -> state.begin(null));
    }
}
