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
        assertTrue(ownership.beginRecovery(player),
                "A replacement player session must be able to retry unresolved recovery");
    }

    @Test void shutdownRejectsNewClaimsAndRecoveryButAllowsExistingOwnershipToFinish() {
        TrainingTransactionOwnership ownership = new TrainingTransactionOwnership();
        UUID active = UUID.randomUUID();
        UUID other = UUID.randomUUID();
        assertTrue(ownership.claim(active));
        ownership.stopAccepting();
        assertFalse(ownership.isAccepting());
        assertFalse(ownership.claim(other));
        assertFalse(ownership.beginRecovery(other));
        assertTrue(ownership.isPending(active));
        ownership.finishTransaction(active, true);
        assertTrue(ownership.isBlocked(active));
    }

    @Test void shutdownDoesNotCancelRecoveryAlreadyInProgress() {
        TrainingTransactionOwnership ownership = new TrainingTransactionOwnership();
        UUID player = UUID.randomUUID();
        assertTrue(ownership.beginRecovery(player));
        ownership.stopAccepting();
        assertTrue(ownership.isBlocked(player));
        ownership.finishRecovery(player, false);
        assertTrue(ownership.isBlocked(player));
        assertFalse(ownership.beginRecovery(player));
    }

    @Test void stopAcceptingIsIdempotent() {
        TrainingTransactionOwnership ownership = new TrainingTransactionOwnership();
        ownership.stopAccepting();
        ownership.stopAccepting();
        assertFalse(ownership.isAccepting());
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
