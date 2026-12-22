package net.therian.worldgen;

import org.bukkit.HeightMap;
import org.bukkit.Material;
import org.bukkit.block.Biome;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Random;

import static org.junit.jupiter.api.Assertions.*;

class TherianChunkGeneratorTest {
    @TempDir Path directory;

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
    void nearestChunkBoundaryHandlesPositiveAndNegativeCoordinates() {
        assertEquals(0, TherianWorldGenPlugin.nearestChunkBoundary(0));
        assertEquals(0, TherianWorldGenPlugin.nearestChunkBoundary(8));
        assertEquals(16, TherianWorldGenPlugin.nearestChunkBoundary(9));
        assertEquals(0, TherianWorldGenPlugin.nearestChunkBoundary(-1));
        assertEquals(-16, TherianWorldGenPlugin.nearestChunkBoundary(-8));
        assertEquals(-16, TherianWorldGenPlugin.nearestChunkBoundary(-9));
    }

    @Test
    void surfaceAndBiomeMappingsMatchTerrainCodes() {
        assertEquals(Material.GRAVEL, TherianChunkGenerator.surfaceMaterial(0, true));
        assertEquals(Material.GRAVEL, TherianChunkGenerator.surfaceMaterial(1, true));
        assertEquals(Material.GRAVEL, TherianChunkGenerator.surfaceMaterial(8, true));
        assertEquals(Material.SAND, TherianChunkGenerator.surfaceMaterial(7, true));
        assertEquals(Material.GRASS_BLOCK, TherianChunkGenerator.surfaceMaterial(1, false));
        assertEquals(Material.GRASS_BLOCK, TherianChunkGenerator.surfaceMaterial(2, false));
        assertEquals(Material.GRASS_BLOCK, TherianChunkGenerator.surfaceMaterial(3, false));
        assertEquals(Material.GRASS_BLOCK, TherianChunkGenerator.surfaceMaterial(4, false));
        assertEquals(Material.GRASS_BLOCK, TherianChunkGenerator.surfaceMaterial(5, false));
        assertEquals(Material.STONE, TherianChunkGenerator.surfaceMaterial(6, false));
        assertEquals(Material.SAND, TherianChunkGenerator.surfaceMaterial(7, false));

        assertEquals(Biome.OCEAN, TherianBiomeProvider.biomeForCode(0));
        assertEquals(Biome.TAIGA, TherianBiomeProvider.biomeForCode(1));
        assertEquals(Biome.WINDSWEPT_HILLS, TherianBiomeProvider.biomeForCode(2));
        assertEquals(Biome.FOREST, TherianBiomeProvider.biomeForCode(3));
        assertEquals(Biome.PLAINS, TherianBiomeProvider.biomeForCode(4));
        assertEquals(Biome.BIRCH_FOREST, TherianBiomeProvider.biomeForCode(5));
        assertEquals(Biome.WINDSWEPT_HILLS, TherianBiomeProvider.biomeForCode(6));
        assertEquals(Biome.BEACH, TherianBiomeProvider.biomeForCode(7));
        assertEquals(Biome.RIVER, TherianBiomeProvider.biomeForCode(8));
        assertEquals(Biome.OCEAN, TherianBiomeProvider.biomeForCode(99));
    }

    @Test
    void biomeProviderReadsPaperWorldBlockCoordinates() throws IOException {
        WorldGenData data = WorldGenData.load(writeTerrainBundle());
        TherianBiomeProvider provider = new TherianBiomeProvider(data);

        assertEquals(Biome.TAIGA, provider.getBiome(null, 5, 83, 5));
        assertEquals(Biome.OCEAN, provider.getBiome(null, 0, 53, 0));
    }

    @Test
    void baseHeightHonorsAllPaperHeightMapsForOceanLandRiverAndLake() throws IOException {
        TherianChunkGenerator generator = new TherianChunkGenerator(WorldGenData.load(writeTerrainBundle()));
        Random random = new Random(1);

        // At the noise stage, stone ends one block below the future terrain surface.
        // Ocean-floor maps exclude fluid; surface and motion-blocking maps include it.
        assertEquals(52, generator.getBaseHeight(null, random, 0, 0, HeightMap.OCEAN_FLOOR));
        assertEquals(52, generator.getBaseHeight(null, random, 0, 0, HeightMap.OCEAN_FLOOR_WG));
        assertEquals(63, generator.getBaseHeight(null, random, 0, 0, HeightMap.WORLD_SURFACE));
        assertEquals(63, generator.getBaseHeight(null, random, 0, 0, HeightMap.WORLD_SURFACE_WG));
        assertEquals(63, generator.getBaseHeight(null, random, 0, 0, HeightMap.MOTION_BLOCKING));
        assertEquals(63, generator.getBaseHeight(null, random, 0, 0, HeightMap.MOTION_BLOCKING_NO_LEAVES));

        // Dry land has stone up to groundY - 1 during noise generation.
        for (HeightMap map : HeightMap.values()) {
            assertEquals(82, generator.getBaseHeight(null, random, 5, 5, map));
        }

        // Freshwater is represented as water over land: ocean-floor maps use
        // the noise-stage stone bed, while other maps include the water surface.
        assertEquals(82, generator.getBaseHeight(null, random, 6, 5, HeightMap.OCEAN_FLOOR));
        assertEquals(88, generator.getBaseHeight(null, random, 6, 5, HeightMap.WORLD_SURFACE));
        assertEquals(82, generator.getBaseHeight(null, random, 7, 5, HeightMap.OCEAN_FLOOR_WG));
        assertEquals(87, generator.getBaseHeight(null, random, 7, 5, HeightMap.MOTION_BLOCKING));
    }

    private Path writeTerrainBundle() throws IOException {
        Path file = directory.resolve("terrain.bundle");
        try (DataOutputStream out = new DataOutputStream(Files.newOutputStream(file))) {
            out.write("THERIAN1".getBytes(java.nio.charset.StandardCharsets.US_ASCII));
            out.writeInt(16);
            out.writeInt(16);
            out.writeInt(63);
            out.writeInt(-64);
            out.writeInt(320);
            out.writeInt(0);
            out.writeInt(0);
            out.writeInt(5);
            out.writeInt(5);

            for (int z = 0; z < 16; z++) {
                for (int x = 0; x < 16; x++) {
                    boolean ocean = x == 0 || x == 15 || z == 0 || z == 15;
                    boolean river = x == 6 && z == 5;
                    boolean lake = x == 7 && z == 5;
                    short ground = (short) (ocean ? -10 : 20);
                    short water = (short) (ocean ? 0 : river ? 25 : lake ? 24 : Short.MIN_VALUE);
                    int flags = ocean ? WorldGenData.FLAG_WATER : WorldGenData.FLAG_LAND;
                    if (river) flags |= WorldGenData.FLAG_WATER | WorldGenData.FLAG_RIVER;
                    if (lake) flags |= WorldGenData.FLAG_WATER | WorldGenData.FLAG_LAKE;
                    out.writeShort(ground);
                    out.writeShort(water);
                    out.writeByte(ocean ? 0 : 1);
                    out.writeByte(flags);
                    out.writeByte(0);
                    out.writeByte(0);
                }
            }
        }
        return file;
    }
}
