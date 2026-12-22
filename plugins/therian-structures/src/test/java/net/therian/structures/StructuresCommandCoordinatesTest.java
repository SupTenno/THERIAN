package net.therian.structures;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class StructuresCommandCoordinatesTest {

    @Test
    void acceptsMinecraftCoordinateIntBoundaries() {
        assertTrue(StructuresCommand.fitsInt(Integer.MIN_VALUE));
        assertTrue(StructuresCommand.fitsInt(Integer.MAX_VALUE));
        assertTrue(StructuresCommand.fitsInt(0));
    }

    @Test
    void rejectsCoordinatesOutsideMinecraftIntRange() {
        assertFalse(StructuresCommand.fitsInt((long) Integer.MIN_VALUE - 1L));
        assertFalse(StructuresCommand.fitsInt((long) Integer.MAX_VALUE + 1L));
    }
}
