package net.therian.structures;

import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertThrows;

class SettlementRoadContractTest {
    private static List<SettlementRoadContract.Point> verticalRoute(int x, int startZ, int endZ) {
        List<SettlementRoadContract.Point> points = new ArrayList<>();
        int step = startZ <= endZ ? 1 : -1;
        for (int z = startZ; ; z += step) {
            points.add(new SettlementRoadContract.Point(x, z));
            if (z == endZ) return points;
        }
    }

    @Test
    void acceptsPlannerRouteFromNorthEntranceToSquarePerimeter() {
        assertDoesNotThrow(() -> SettlementRoadContract.validateRoute(
                14, 20, 11, 0, 0,
                List.of(
                        new SettlementRoadContract.Point(14, 14),
                        new SettlementRoadContract.Point(13, 14),
                        new SettlementRoadContract.Point(12, 14),
                        new SettlementRoadContract.Point(11, 14),
                        new SettlementRoadContract.Point(10, 14),
                        new SettlementRoadContract.Point(10, 13),
                        new SettlementRoadContract.Point(10, 12),
                        new SettlementRoadContract.Point(10, 11),
                        new SettlementRoadContract.Point(10, 10),
                        new SettlementRoadContract.Point(9, 10),
                        new SettlementRoadContract.Point(9, 9)
                )));
    }

    @Test
    void rejectsRouteThatDoesNotStartAtBuildingEntrance() {
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(
                        9, 20, 11, 0, 0, verticalRoute(8, 14, 0)));
    }

    @Test
    void rejectsRouteThatDoesNotReachSquarePerimeter() {
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(
                        9, 20, 11, 0, 0, verticalRoute(9, 14, 10)));
    }

    @Test
    void rejectsRouteThatCutsThroughThePublicSquareInterior() {
        List<SettlementRoadContract.Point> points = new ArrayList<>();
        for (int x = 14; x >= 0; x--) points.add(new SettlementRoadContract.Point(x, 14));
        for (int z = 13; z >= 0; z--) points.add(new SettlementRoadContract.Point(0, z));
        for (int x = 1; x <= 9; x++) points.add(new SettlementRoadContract.Point(x, 0));

        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(14, 20, 11, 0, 0, points));
    }

    @Test
    void rejectsDiscontinuousOrRepeatedRouteCoordinates() {
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(
                        9, 20, 11, 0, 0,
                        List.of(
                                new SettlementRoadContract.Point(9, 14),
                                new SettlementRoadContract.Point(7, 14),
                                new SettlementRoadContract.Point(9, 0)
                        )));
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(
                        9, 20, 11, 0, 0,
                        List.of(
                                new SettlementRoadContract.Point(9, 14),
                                new SettlementRoadContract.Point(9, 13),
                                new SettlementRoadContract.Point(9, 14),
                                new SettlementRoadContract.Point(9, 0)
                        )));
    }
}
