package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class TrainingTransactionOwnershipTest {
    @Test void onlyOneLiveTransactionCanClaimPlayer() {
        TrainingTransactionOwnership ownership = new TrainingTransactionOwnership();
        UUID player = UUID.randomUUID();
        assertTrue(ownership.claim(player));
        assertFalse(ownership.claim(player));
        assertTrue(ownership.isBlocked(player));
        ownership.release(player);
        assertTrue(ownership.claim(player));
    }

    @Test void recoveryAndNewTransactionCannotOwnPlayerAtSameTime() {
        TrainingTransactionOwnership ownership = new TrainingTransactionOwnership();
        UUID player = UUID.randomUUID();
        assertTrue(ownership.beginRecovery(player));
        assertFalse(ownership.claim(player));
        assertFalse(ownership.beginRecovery(player));
        ownership.finishRecovery(player, true);
        assertTrue(ownership.claim(player));
    }

    @Test void recoveryCannotStartWhileTransactionIsLive() {
        TrainingTransactionOwnership ownership = new TrainingTransactionOwnership();
        UUID player = UUID.randomUUID();
        assertTrue(ownership.claim(player));
        assertFalse(ownership.beginRecovery(player));
        ownership.finishTransaction(player, true);
        assertTrue(ownership.isBlocked(player));
        assertTrue(ownership.beginRecovery(player));
    }

    @Test void unresolvedRecoveryKeepsPlayerBlocked() {
        TrainingTransactionOwnership ownership = new TrainingTransactionOwnership();
        UUID player = UUID.randomUUID();
        assertTrue(ownership.beginRecovery(player));
        ownership.finishRecovery(player, false);
        assertTrue(ownership.isBlocked(player));
        assertFalse(ownership.claim(player));
    }

    @Test void successfulRecoveryAllowsNewTransaction() {
        TrainingTransactionOwnership ownership = new TrainingTransactionOwnership();
        UUID player = UUID.randomUUID();
        assertTrue(ownership.beginRecovery(player));
        ownership.finishRecovery(player, true);
        assertFalse(ownership.isBlocked(player));
        assertTrue(ownership.claim(player));
    }
}
