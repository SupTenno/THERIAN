package net.therian.core.skills;

/**
 * Training transaction lifecycle states.
 *
 * This enum defines the allowed state transitions only; it is not a journal
 * and does not make inventory/profile updates crash-safe by itself.
 */
public enum TrainingTransactionState {
    PREPARED,
    RESERVED,
    PROFILE_COMMITTED,
    REFUND_PENDING,
    SETTLED,
    RECOVERY_REQUIRED,
    ABORTED;

    /**
     * Returns whether this state may move directly to {@code next}.
     * Terminal states deliberately have no outgoing transitions.
     */
    public boolean canTransitionTo(TrainingTransactionState next) {
        if (next == null) return false;
        return switch (this) {
            case PREPARED -> next == RESERVED
                    || next == ABORTED
                    || next == RECOVERY_REQUIRED;
            case RESERVED -> next == PROFILE_COMMITTED
                    || next == REFUND_PENDING
                    || next == RECOVERY_REQUIRED;
            case REFUND_PENDING -> next == ABORTED
                    || next == RECOVERY_REQUIRED;
            case PROFILE_COMMITTED -> next == SETTLED || next == RECOVERY_REQUIRED;
            case SETTLED, RECOVERY_REQUIRED, ABORTED -> false;
        };
    }

    /**
     * Validates and returns the next state without mutating this enum value.
     *
     * @throws IllegalStateException when the requested transition is invalid
     */
    public TrainingTransactionState transitionTo(TrainingTransactionState next) {
        if (!canTransitionTo(next)) {
            throw new IllegalStateException("Invalid training transaction transition: "
                    + this + " -> " + next);
        }
        return next;
    }
}
