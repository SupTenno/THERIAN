package net.therian.structures;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class PlacementGeometryTest {
    @Test
    void oddFootprintIsCenteredWithoutLosingBlocks() {
        PlacementGeometry.Bounds bounds = PlacementGeometry.centered(10, -4, 5, 3);
        assertEquals(new PlacementGeometry.Bounds(8, 12, -5, -3), bounds);
    }

    @Test
    void quarterTurnsSwapFootprintDimensions() {
        assertEquals(5, PlacementGeometry.rotatedWidth(5, 3, 0));
        assertEquals(3, PlacementGeometry.rotatedLength(5, 3, 0));
        assertEquals(3, PlacementGeometry.rotatedWidth(5, 3, 90));
        assertEquals(5, PlacementGeometry.rotatedLength(5, 3, 90));
        assertEquals(5, PlacementGeometry.rotatedWidth(5, 3, 180));
        assertEquals(3, PlacementGeometry.rotatedLength(5, 3, 180));
        assertEquals(3, PlacementGeometry.rotatedWidth(5, 3, 270));
        assertEquals(5, PlacementGeometry.rotatedLength(5, 3, 270));
    }

    @Test
    void rejectsUnsupportedRotation() {
        assertThrows(IllegalArgumentException.class,
                () -> PlacementGeometry.rotatedWidth(5, 3, 45));
    }

    @Test
    void detectsTouchingAndOverlappingFootprints() {
        PlacementGeometry.Bounds first = PlacementGeometry.centered(0, 0, 3, 3);
        PlacementGeometry.Bounds touching = PlacementGeometry.centered(3, 0, 3, 3);
        PlacementGeometry.Bounds separated = PlacementGeometry.centered(4, 0, 3, 3);
        assertFalse(first.intersects(touching));
        assertFalse(first.intersects(separated));
        assertTrue(first.intersects(PlacementGeometry.centered(2, 0, 3, 3)));
    }

    @Test
    void checksWorldBorderAsHalfOpenBlockArea() {
        PlacementGeometry.Bounds inside = PlacementGeometry.centered(0, 0, 3, 3);
        PlacementGeometry.Bounds outside = PlacementGeometry.centered(49, 0, 3, 3);
        assertTrue(PlacementGeometry.insideWorldBorder(inside, 0.0, 0.0, 100.0));
        assertFalse(PlacementGeometry.insideWorldBorder(outside, 0.0, 0.0, 100.0));
        // A border shrink between preflight and paste must be detected by a fresh check.
        assertFalse(PlacementGeometry.insideWorldBorder(inside, 0.0, 0.0, 2.0));
        assertFalse(PlacementGeometry.insideWorldBorder(inside, 0.0, 0.0, Double.NaN));
        PlacementGeometry.Bounds overflowEdge = PlacementGeometry.centered(Integer.MIN_VALUE, 0, 63, 63);
        assertFalse(PlacementGeometry.insideWorldBorder(overflowEdge, 0.0, 0.0, 100.0));
    }
}
