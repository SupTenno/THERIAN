package net.therian.structures;

/**
 * Pure footprint geometry shared by settlement preflight and unit tests.
 * Coordinates identify the footprint center; dimensions count whole blocks.
 */
final class PlacementGeometry {
    private PlacementGeometry() { }

    static int rotatedWidth(int width, int length, int rotation) {
        validateRotation(rotation);
        return rotation % 180 == 0 ? width : length;
    }

    static int rotatedLength(int width, int length, int rotation) {
        validateRotation(rotation);
        return rotation % 180 == 0 ? length : width;
    }

    static Bounds centered(int x, int z, int width, int length) {
        if (width < 1 || length < 1) {
            throw new IllegalArgumentException("footprint dimensions must be positive");
        }
        int halfX = (width - 1) / 2;
        int halfZ = (length - 1) / 2;
        return new Bounds((long) x - halfX, (long) x + (width - 1L - halfX),
                (long) z - halfZ, (long) z + (length - 1L - halfZ));
    }

    static boolean insideWorldBorder(Bounds bounds, double centerX, double centerZ, double size) {
        if (!Double.isFinite(centerX) || !Double.isFinite(centerZ)
                || !Double.isFinite(size) || size <= 0.0) {
            return false;
        }
        double half = size / 2.0;
        return bounds.minX() >= centerX - half && bounds.maxX() < centerX + half
                && bounds.minZ() >= centerZ - half && bounds.maxZ() < centerZ + half;
    }

    private static void validateRotation(int rotation) {
        if (rotation != 0 && rotation != 90 && rotation != 180 && rotation != 270) {
            throw new IllegalArgumentException("rotation must be 0, 90, 180 or 270");
        }
    }

    record Bounds(long minX, long maxX, long minZ, long maxZ) {
        boolean intersects(Bounds other) {
            return minX <= other.maxX && maxX >= other.minX
                    && minZ <= other.maxZ && maxZ >= other.minZ;
        }
    }
}
