package net.therian.worldgen;

import org.bukkit.World;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class TherianChunkGeneratorTest {
    @Test
    void acceptsOnlyNormalWorldEnvironment() {
        assertDoesNotThrow(() ->
                TherianChunkGenerator.validateEnvironment(World.Environment.NORMAL));
        assertThrows(IllegalStateException.class, () ->
                TherianChunkGenerator.validateEnvironment(World.Environment.NETHER));
        assertThrows(IllegalStateException.class, () ->
                TherianChunkGenerator.validateEnvironment(World.Environment.THE_END));
    }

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
        assertDoesNotThrow(() ->
                TherianChunkGenerator.validateGenerationHeightBounds(-64, 320, 40, 43));
    }

    @Test
    void acceptsSpawnWithGroundAndTwoClearanceBlocksInsideWorld() {
        assertDoesNotThrow(() -> TherianChunkGenerator.validateSpawnHeight(63, -64, 320));
        assertDoesNotThrow(() -> TherianChunkGenerator.validateSpawnHeight(317, -64, 320));
    }

    @Test
    void rejectsSpawnBelowWorldOrWithoutTwoBlocksOfHeadroom() {
        assertThrows(IllegalStateException.class,
                () -> TherianChunkGenerator.validateSpawnHeight(-65, -64, 320));
        assertThrows(IllegalStateException.class,
                () -> TherianChunkGenerator.validateSpawnHeight(318, -64, 320));
        assertThrows(IllegalStateException.class,
                () -> TherianChunkGenerator.validateSpawnHeight(63, 0, 64));
    }

}
