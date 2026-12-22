package net.therian.structures;

import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Validates that each road polyline connects its building entrance to the public-square perimeter. */
final class SettlementRoadContract {
    static final int PLAZA_RADIUS = 9;

    private SettlementRoadContract() {}

    record Point(int x, int z) {}

    static void validateRoute(
            int buildingX,
            int buildingZ,
            int buildingLength,
            int centerX,
            int centerZ,
            int siteRadius,
            List<Point> points
    ) {
        if (buildingLength < 1) {
            throw new IllegalArgumentException("Building length must be positive.");
        }
        requireSiteRadius(siteRadius);
        if (points == null || points.size() < 2) {
            throw new IllegalArgumentException("Road route must contain at least two points.");
        }

        long expectedStartZ = (long) buildingZ - (buildingLength - 1L) / 2L - 1L;
        Point first = points.get(0);
        if (first.x() != buildingX || first.z() != expectedStartZ) {
            throw new IllegalArgumentException(
                    "Road route must start one block north of its building entrance.");
        }

        Set<Point> visited = new HashSet<>();
        for (int index = 0; index < points.size(); index++) {
            Point point = points.get(index);
            if (!visited.add(point)) {
                throw new IllegalArgumentException("Road route must not revisit a coordinate.");
            }
            if (index > 0) {
                Point previous = points.get(index - 1);
                long distance = Math.abs((long) point.x() - previous.x())
                        + Math.abs((long) point.z() - previous.z());
                if (distance != 1L) {
                    throw new IllegalArgumentException("Road route must use contiguous four-neighbour cells.");
                }
            }
            if (Math.hypot((double) point.x() - centerX, (double) point.z() - centerZ) > siteRadius) {
                throw new IllegalArgumentException("Road route must stay inside the settlement site radius.");
            }
            if (index < points.size() - 1) {
                long plazaDx = Math.abs((long) point.x() - centerX);
                long plazaDz = Math.abs((long) point.z() - centerZ);
                if (plazaDx <= PLAZA_RADIUS && plazaDz <= PLAZA_RADIUS) {
                    throw new IllegalArgumentException(
                            "Road route must approach the public-square perimeter from outside.");
                }
            }
        }

        Point last = points.get(points.size() - 1);
        long dx = Math.abs((long) last.x() - centerX);
        long dz = Math.abs((long) last.z() - centerZ);
        if (dx > PLAZA_RADIUS || dz > PLAZA_RADIUS
                || Math.max(dx, dz) != PLAZA_RADIUS) {
            throw new IllegalArgumentException(
                    "Road route must terminate on the public-square perimeter.");
        }
    }

    static void validateFootprintWithinSiteRadius(
            int buildingX,
            int buildingZ,
            int width,
            int length,
            int centerX,
            int centerZ,
            int siteRadius
    ) {
        if (width < 1 || length < 1) {
            throw new IllegalArgumentException("Building footprint dimensions must be positive.");
        }
        requireSiteRadius(siteRadius);

        long minX = (long) buildingX - (width - 1L) / 2L;
        long minZ = (long) buildingZ - (length - 1L) / 2L;
        long maxX = minX + width - 1L;
        long maxZ = minZ + length - 1L;
        double farthestX = Math.max(
                Math.abs((double) minX - centerX),
                Math.abs((double) maxX - centerX));
        double farthestZ = Math.max(
                Math.abs((double) minZ - centerZ),
                Math.abs((double) maxZ - centerZ));
        if (Math.hypot(farthestX, farthestZ) > siteRadius) {
            throw new IllegalArgumentException("Building footprint must stay inside the settlement site radius.");
        }
    }

    private static void requireSiteRadius(int siteRadius) {
        if (siteRadius < 12) {
            throw new IllegalArgumentException("Settlement site radius must be at least 12 blocks.");
        }
    }
}
