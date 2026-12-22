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

    private static List<SettlementRoadContract.Point> horizontalRoute(int startX, int endX, int z) {
        List<SettlementRoadContract.Point> points = new ArrayList<>();
        int step = startX <= endX ? 1 : -1;
        for (int x = startX; ; x += step) {
            points.add(new SettlementRoadContract.Point(x, z));
            if (x == endX) return points;
        }
    }

    @Test
    void acceptsPlannerRouteFromOutsideToSquarePerimeter() {
        assertDoesNotThrow(() -> SettlementRoadContract.validateRoute(
                20, 0, 1, 0, 0, 24, horizontalRoute(20, 9, -1)));
    }

    @Test
    void rejectsRouteThatDoesNotStartAtBuildingEntrance() {
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(
                        9, 20, 11, 0, 0, 48, verticalRoute(8, 14, 0)));
    }

    @Test
    void rejectsRouteThatTraversesPublicSquareBeforeReachingPerimeter() {
        List<SettlementRoadContract.Point> points = new ArrayList<>();
        for (int x = 20; x >= 0; x--) {
            points.add(new SettlementRoadContract.Point(x, 0));
        }
        for (int z = -1; z >= -9; z--) {
            points.add(new SettlementRoadContract.Point(0, z));
        }
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(20, 1, 1, 0, 0, 48, points));
    }

    @Test
    void rejectsRouteThatDoesNotReachSquarePerimeter() {
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(
                        9, 20, 11, 0, 0, 48, verticalRoute(9, 14, 10)));
    }

    @Test
    void rejectsRouteDetoursOutsideSettlementRadius() {
        List<SettlementRoadContract.Point> points = new ArrayList<>(horizontalRoute(20, 30, 0));
        points.add(new SettlementRoadContract.Point(30, -1));
        for (int x = 29; x >= 9; x--) {
            points.add(new SettlementRoadContract.Point(x, -1));
        }

        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(20, 1, 1, 0, 0, 24, points));
    }

    @Test
    void validatesEveryCornerOfBuildingFootprintAgainstSettlementRadius() {
        assertDoesNotThrow(() ->
                SettlementRoadContract.validateFootprintWithinSiteRadius(20, 0, 3, 3, 0, 0, 24));
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateFootprintWithinSiteRadius(20, 0, 5, 5, 0, 0, 20));
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateFootprintWithinSiteRadius(20, 0, 3, 3, 0, 0, 11));
    }

    @Test
    void rejectsDiscontinuousOrRepeatedRouteCoordinates() {
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(
                        9, 20, 11, 0, 0, 48,
                        List.of(
                                new SettlementRoadContract.Point(9, 14),
                                new SettlementRoadContract.Point(7, 14),
                                new SettlementRoadContract.Point(9, 0)
                        )));
        assertThrows(IllegalArgumentException.class, () ->
                SettlementRoadContract.validateRoute(
                        9, 20, 11, 0, 0, 48,
                        List.of(
                                new SettlementRoadContract.Point(9, 14),
                                new SettlementRoadContract.Point(9, 13),
                                new SettlementRoadContract.Point(9, 14),
                                new SettlementRoadContract.Point(9, 0)
                        )));
    }
}
