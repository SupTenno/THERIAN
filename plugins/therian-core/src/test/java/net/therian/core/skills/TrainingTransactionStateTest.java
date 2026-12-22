package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class TrainingTransactionStateTest {
    @Test
    void allowsOnlyDocumentedForwardTransitions() {
        assertTrue(TrainingTransactionState.PREPARED.canTransitionTo(TrainingTransactionState.RESERVED));
        assertTrue(TrainingTransactionState.PREPARED.canTransitionTo(TrainingTransactionState.ABORTED));
        assertTrue(TrainingTransactionState.PREPARED.canTransitionTo(TrainingTransactionState.RECOVERY_REQUIRED));
        assertTrue(TrainingTransactionState.RESERVED.canTransitionTo(TrainingTransactionState.PROFILE_COMMITTED));
        assertTrue(TrainingTransactionState.RESERVED.canTransitionTo(TrainingTransactionState.REFUND_PENDING));
        assertTrue(TrainingTransactionState.RESERVED.canTransitionTo(TrainingTransactionState.RECOVERY_REQUIRED));
        assertTrue(TrainingTransactionState.REFUND_PENDING.canTransitionTo(TrainingTransactionState.ABORTED));
        assertTrue(TrainingTransactionState.REFUND_PENDING.canTransitionTo(TrainingTransactionState.RECOVERY_REQUIRED));
        assertTrue(TrainingTransactionState.PROFILE_COMMITTED.canTransitionTo(TrainingTransactionState.SETTLED));
        assertTrue(TrainingTransactionState.PROFILE_COMMITTED.canTransitionTo(TrainingTransactionState.RECOVERY_REQUIRED));
    }

    @Test
    void rejectsSkippingOrReversingTransactionStages() {
        assertFalse(TrainingTransactionState.PREPARED.canTransitionTo(TrainingTransactionState.PROFILE_COMMITTED));
        assertFalse(TrainingTransactionState.PREPARED.canTransitionTo(TrainingTransactionState.SETTLED));
        assertFalse(TrainingTransactionState.RESERVED.canTransitionTo(TrainingTransactionState.SETTLED));
        assertFalse(TrainingTransactionState.RESERVED.canTransitionTo(TrainingTransactionState.ABORTED));
        assertFalse(TrainingTransactionState.REFUND_PENDING.canTransitionTo(TrainingTransactionState.SETTLED));
        assertFalse(TrainingTransactionState.REFUND_PENDING.canTransitionTo(TrainingTransactionState.PROFILE_COMMITTED));
        assertFalse(TrainingTransactionState.PROFILE_COMMITTED.canTransitionTo(TrainingTransactionState.RESERVED));
        assertFalse(TrainingTransactionState.PROFILE_COMMITTED.canTransitionTo(TrainingTransactionState.REFUND_PENDING));
        assertFalse(TrainingTransactionState.SETTLED.canTransitionTo(TrainingTransactionState.RECOVERY_REQUIRED));
        assertFalse(TrainingTransactionState.ABORTED.canTransitionTo(TrainingTransactionState.RESERVED));
        assertFalse(TrainingTransactionState.RECOVERY_REQUIRED.canTransitionTo(TrainingTransactionState.ABORTED));
    }

    @Test
    void transitionToReturnsNextStateAndRejectsInvalidTransitions() {
        assertEquals(TrainingTransactionState.RESERVED,
                TrainingTransactionState.PREPARED.transitionTo(TrainingTransactionState.RESERVED));
        assertThrows(IllegalStateException.class,
                () -> TrainingTransactionState.RESERVED.transitionTo(TrainingTransactionState.SETTLED));
        assertThrows(IllegalStateException.class,
                () -> TrainingTransactionState.SETTLED.transitionTo(TrainingTransactionState.SETTLED));
        assertThrows(IllegalStateException.class,
                () -> TrainingTransactionState.PREPARED.transitionTo(null));
    }

    @Test
    void recoveryAndTerminalStatesCannotBeReopened() {
        for (TrainingTransactionState terminal : new TrainingTransactionState[]{
                TrainingTransactionState.SETTLED,
                TrainingTransactionState.RECOVERY_REQUIRED,
                TrainingTransactionState.ABORTED
        }) {
            for (TrainingTransactionState next : TrainingTransactionState.values()) {
                assertFalse(terminal.canTransitionTo(next), terminal + " -> " + next);
            }
        }
    }
}
