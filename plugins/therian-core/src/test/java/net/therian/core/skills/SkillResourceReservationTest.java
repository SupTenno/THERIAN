package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class SkillResourceReservationTest {
    @Test
    void remainsPendingUntilPersistenceFinishes() {
        SkillResourceReservation reservation = new SkillResourceReservation();

        assertTrue(reservation.isPending());
        assertFalse(reservation.shouldRefund());
    }

    @Test
    void successfulPersistenceConsumesTheReservedCost() {
        SkillResourceReservation reservation = new SkillResourceReservation();

        reservation.complete(true);

        assertFalse(reservation.isPending());
        assertFalse(reservation.shouldRefund());
    }

    @Test
    void failedPersistenceMarksTheReservedCostForRefund() {
        SkillResourceReservation reservation = new SkillResourceReservation();

        reservation.complete(false);

        assertFalse(reservation.isPending());
        assertTrue(reservation.shouldRefund());
    }

    @Test
    void firstCompletionWinsAndCannotTurnARefundIntoAConsumedCost() {
        SkillResourceReservation reservation = new SkillResourceReservation();

        reservation.complete(false);
        reservation.complete(true);

        assertTrue(reservation.shouldRefund());
    }

    @Test
    void firstCompletionWinsAndCannotRefundACommittedSkill() {
        SkillResourceReservation reservation = new SkillResourceReservation();

        reservation.complete(true);
        reservation.complete(false);

        assertFalse(reservation.shouldRefund());
    }
}
