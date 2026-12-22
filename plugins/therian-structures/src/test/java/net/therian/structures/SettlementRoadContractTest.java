package net.therian.structures;

import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertThrows;

class SettlementRoadContractTest {
    @Test
    void acceptsPlannerRouteFromNorthEntranceToSquarePerimeter() {
        assertDoesNotThrow(() -> SettlementRoadContract.validateRoute(
                20, 30, 11, 0, 0,
                List.of(
                        new SettlementRoadContract.Point(20, 24),
                        new SettlementRoadContract.Point(19, 24),
                        new SettlementRoadContract.Point(18, 24),
                        new SettlementRoadContract.Point(18, 23),
                        new SettlementRoadContract.Point(18, 22),
                        new SettlementRoadContract.Point(18, 21),
                        new SettlementRoadContract.Point(18, 20),
                        new SettlementRoadContract.Point(18, 19),
                        new SettlementRoadContract.Point(18, 18),
                        new SettlementRoadContract.Point(18, 17),
                        new SettlementRoadContract.Point(18, 16),
                        new SettlementRoadContract.Point(18, 15),
                        new SettlementRoadContract.Point(18, 14),
                        new SettlementRoadContract.Point(18, 13),
                        new SettlementRoadContract.Point(18, 12),
                        new SettlementRoadContract.Point(18, 11),
                        new SettlementRoadContract.Point(18, 10),
                        new SettlementRoadContract.Point(18, 9)
                )));
    }

    @Test
    void rejectsRouteThatDoesNotStartAtBuildingEntrance() {
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(
                        20, 30, 11, 0, 0,
                        List.of(
                                new SettlementRoadContract.Point(19, 24),
                                new SettlementRoadContract.Point(18, 24),
                                new SettlementRoadContract.Point(18, 9)
                        )));
    }

    @Test
    void rejectsRouteThatDoesNotReachSquarePerimeter() {
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(
                        20, 30, 11, 0, 0,
                        List.of(
                                new SettlementRoadContract.Point(20, 24),
                                new SettlementRoadContract.Point(19, 24),
                                new SettlementRoadContract.Point(18, 23)
                        )));
    }

    @Test
    void rejectsDiscontinuousOrRepeatedRouteCoordinates() {
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(
                        20, 30, 11, 0, 0,
                        List.of(
                                new SettlementRoadContract.Point(20, 24),
                                new SettlementRoadContract.Point(18, 24),
                                new SettlementRoadContract.Point(18, 9)
                        )));
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(
                        20, 30, 11, 0, 0,
                        List.of(
                                new SettlementRoadContract.Point(20, 24),
                                new SettlementRoadContract.Point(19, 24),
                                new SettlementRoadContract.Point(20, 24),
                                new SettlementRoadContract.Point(20, 9)
                        )));
    }
}
