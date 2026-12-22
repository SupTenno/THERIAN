package net.therian.core.skills;

import java.util.concurrent.atomic.AtomicReference;

/**
 * Tracks whether a deducted skill-learning cost is refundable after its
 * asynchronous profile write completes.
 */
final class SkillResourceReservation {
    enum Outcome {
        PENDING,
        CONSUMED,
        REFUND
    }

    private final AtomicReference<Outcome> outcome = new AtomicReference<>(Outcome.PENDING);

    void complete(boolean persisted) {
        outcome.compareAndSet(Outcome.PENDING, persisted ? Outcome.CONSUMED : Outcome.REFUND);
    }

    boolean shouldRefund() {
        return outcome.get() == Outcome.REFUND;
    }

    boolean isPending() {
        return outcome.get() == Outcome.PENDING;
    }
}
