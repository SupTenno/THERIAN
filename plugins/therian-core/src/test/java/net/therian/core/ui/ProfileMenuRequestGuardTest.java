package net.therian.core.ui;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ProfileMenuRequestGuardTest {
    @Test
    void acceptsCallbackForSamePlayerAndSameInventory() {
        Object player = new Object();
        Object inventory = new Object();

        assertTrue(ProfileMenuRequestGuard.isCurrentSession(player, player));
        assertTrue(ProfileMenuRequestGuard.isSameSessionAndView(player, player, inventory, inventory));
    }

    @Test
    void rejectsCallbackFromPreviousPlayerSession() {
        Object previousSession = new Object();
        Object rejoinedSession = new Object();
        Object inventory = new Object();

        assertFalse(ProfileMenuRequestGuard.isCurrentSession(previousSession, rejoinedSession));
        assertFalse(ProfileMenuRequestGuard.isSameSessionAndView(
                previousSession, rejoinedSession, inventory, inventory));
    }

    @Test
    void rejectsCallbackAfterPlayerOpenedAnotherInventory() {
        Object player = new Object();
        Object requestedInventory = new Object();
        Object currentInventory = new Object();

        assertTrue(ProfileMenuRequestGuard.isCurrentSession(player, player));
        assertFalse(ProfileMenuRequestGuard.isSameSessionAndView(
                player, player, requestedInventory, currentInventory));
    }

    @Test
    void rejectsMissingExpectedPlayerOrInventory() {
        Object player = new Object();
        Object inventory = new Object();

        assertFalse(ProfileMenuRequestGuard.isCurrentSession(null, player));
        assertFalse(ProfileMenuRequestGuard.isCurrentSession(player, null));
        assertFalse(ProfileMenuRequestGuard.isSameSessionAndView(player, player, null, inventory));
        assertFalse(ProfileMenuRequestGuard.isSameSessionAndView(player, player, inventory, null));
    }
}
