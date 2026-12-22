package net.therian.worldgen;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class TherianChunkGeneratorTest {
    @Test
    void canopyMustRemainInsideChunkLocalCoordinates() {
        assertFalse(TherianChunkGenerator.treeCanopyFitsChunk(0, 8));
        assertFalse(TherianChunkGenerator.treeCanopyFitsChunk(1, 8));
        assertTrue(TherianChunkGenerator.treeCanopyFitsChunk(2, 2));
        assertTrue(TherianChunkGenerator.treeCanopyFitsChunk(13, 13));
        assertFalse(TherianChunkGenerator.treeCanopyFitsChunk(14, 8));
        assertFalse(TherianChunkGenerator.treeCanopyFitsChunk(8, 15));
    }

    @Test
    void canopyBoundsAreSymmetricOnEveryChunkEdge() {
        for (int coordinate = 0; coordinate < 16; coordinate++) {
            assertEquals(coordinate >= 2 && coordinate <= 13,
                    TherianChunkGenerator.treeCanopyFitsChunk(coordinate, 8));
            assertEquals(coordinate >= 2 && coordinate <= 13,
                    TherianChunkGenerator.treeCanopyFitsChunk(8, coordinate));
        }
    }
}
