package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class MasteryAwardGateTest {
    private static final long COOLDOWN = 1_000_000_000L;

    @Test
    void onlyOneAwardCanBePendingForAPlayerAndWeapon() {
        MasteryAwardGate gate = new MasteryAwardGate();

        assertTrue(gate.tryBegin("player:therian:sword", 1L, 100L, COOLDOWN));
        assertFalse(gate.tryBegin("player:therian:sword", 1L, 200L, COOLDOWN));
    }

    @Test
    void failedPersistenceReleasesReservationWithoutStartingCooldown() {
        MasteryAwardGate gate = new MasteryAwardGate();
        String key = "player:therian:sword";

        assertTrue(gate.tryBegin(key, 1L, 100L, COOLDOWN));
        assertTrue(gate.complete(key, 1L, 200L, COOLDOWN, false));
        assertTrue(gate.tryBegin(key, 1L, 201L, COOLDOWN));
    }

    @Test
    void successfulPersistenceStartsCooldown() {
        MasteryAwardGate gate = new MasteryAwardGate();
        String key = "player:therian:sword";

        assertTrue(gate.tryBegin(key, 1L, 100L, COOLDOWN));
        assertTrue(gate.complete(key, 1L, 200L, COOLDOWN, true));
        assertFalse(gate.tryBegin(key, 1L, 200L + COOLDOWN - 1L, COOLDOWN));
        assertTrue(gate.tryBegin(key, 1L, 200L + COOLDOWN, COOLDOWN));
    }

    @Test
    void staleCompletionCannotClearNewSessionReservation() {
        MasteryAwardGate gate = new MasteryAwardGate();
        String key = "player:therian:sword";

        assertTrue(gate.tryBegin(key, 10L, 100L, COOLDOWN));
        gate.clearPrefix("player:");
        assertTrue(gate.tryBegin(key, 11L, 200L, COOLDOWN));

        assertFalse(gate.complete(key, 10L, 300L, COOLDOWN, true));
        assertFalse(gate.tryBegin(key, 11L, 400L, COOLDOWN));
        assertTrue(gate.complete(key, 11L, 500L, COOLDOWN, true));
    }

    @Test
    void clearingPlayerPrefixRemovesPendingAndCooldownState() {
        MasteryAwardGate gate = new MasteryAwardGate();
        assertTrue(gate.tryBegin("player:therian:sword", 1L, 100L, COOLDOWN));
        assertTrue(gate.complete("player:therian:sword", 1L, 200L, COOLDOWN, true));

        gate.clearPrefix("player:");

        assertTrue(gate.tryBegin("player:therian:sword", 2L, 201L, COOLDOWN));
        assertFalse(gate.tryBegin("other:therian:sword", 2L, 201L, COOLDOWN));
    }

    @Test
    void invalidArgumentsAreRejected() {
        MasteryAwardGate gate = new MasteryAwardGate();

        assertThrows(IllegalArgumentException.class,
                () -> gate.tryBegin("", 1L, 0L, COOLDOWN));
        assertThrows(IllegalArgumentException.class,
                () -> gate.tryBegin("player:weapon", 1L, 0L, -1L));
        assertThrows(IllegalArgumentException.class,
                () -> gate.complete(null, 1L, 0L, COOLDOWN, false));
        assertThrows(IllegalArgumentException.class, () -> gate.clearPrefix(null));
    }
}
