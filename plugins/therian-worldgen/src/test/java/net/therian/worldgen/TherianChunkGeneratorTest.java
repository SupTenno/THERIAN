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
    @Test
    void acceptsChunkHeightRangeContainingTerrainBundle() {
        assertDoesNotThrow(() ->
                TherianChunkGenerator.validateGenerationHeightBounds(-64, 320, -64, 320));
        assertDoesNotThrow(() ->
                TherianChunkGenerator.validateGenerationHeightBounds(-64, 320, -80, 400));
    }

    @Test
    void rejectsChunkHeightRangeThatDoesNotOverlapTerrainBundle() {
        assertThrows(IllegalStateException.class, () ->
                TherianChunkGenerator.validateGenerationHeightBounds(-64, 320, 320, 512));
        assertThrows(IllegalStateException.class, () ->
                TherianChunkGenerator.validateGenerationHeightBounds(-64, 320, -256, -64));
    }

    @Test
    void rejectsChunkHeightOverlapTooNarrowForTerrainSurface() {
        assertThrows(IllegalStateException.class, () ->
                TherianChunkGenerator.validateGenerationHeightBounds(-64, 320, 40, 42));
        assertThrows(IllegalStateException.class, () ->
                TherianChunkGenerator.validateGenerationHeightBounds(-64, 320, 40, 43));
    }

}
