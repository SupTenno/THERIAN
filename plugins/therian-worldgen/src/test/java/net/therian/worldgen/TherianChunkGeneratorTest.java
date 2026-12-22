package net.therian.worldgen;

import org.bukkit.HeightMap;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.generator.ChunkGenerator;
import org.bukkit.generator.WorldInfo;
import org.bukkit.block.Biome;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.DataOutputStream;
import java.io.IOException;
import java.lang.reflect.Proxy;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

import static org.junit.jupiter.api.Assertions.*;

class TherianChunkGeneratorTest {
    @TempDir Path directory;

    @Test
    void acceptsOnlyNormalWorldEnvironment() {
        assertDoesNotThrow(() ->
                TherianChunkGenerator.validateEnvironment(World.Environment.NORMAL));
        assertThrows(IllegalStateException.class, () ->
                TherianChunkGenerator.validateEnvironment(World.Environment.NETHER));
        assertThrows(IllegalStateException.class, () ->
                TherianChunkGenerator.validateEnvironment(World.Environment.THE_END));
        assertThrows(IllegalStateException.class, () ->
                TherianChunkGenerator.validateEnvironment(World.Environment.CUSTOM));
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
    void surfaceVerificationNeverInspectsReservedBedrockFoundationAsFiller() {
        int minY = -64;

        assertFalse(TherianWorldGenPlugin.isAboveBedrockFoundation(minY, minY));
        assertFalse(TherianWorldGenPlugin.isAboveBedrockFoundation(minY + 1, minY));
        assertFalse(TherianWorldGenPlugin.isAboveBedrockFoundation(minY + 2, minY));
        assertFalse(TherianWorldGenPlugin.isAboveBedrockFoundation(minY + 3, minY));
        assertFalse(TherianWorldGenPlugin.isAboveBedrockFoundation(minY + 4, minY));
        assertTrue(TherianWorldGenPlugin.isAboveBedrockFoundation(minY + 5, minY));
        assertTrue(TherianWorldGenPlugin.isAboveBedrockFoundation(minY + 6, minY));
        assertFalse(TherianWorldGenPlugin.isAboveBedrockFoundation(Integer.MIN_VALUE, Integer.MAX_VALUE));
    }

    @Test
    void nearestChunkBoundaryHandlesPositiveAndNegativeCoordinates() {
        assertEquals(0, TherianWorldGenPlugin.nearestChunkBoundary(0));
        assertEquals(0, TherianWorldGenPlugin.nearestChunkBoundary(8));
        assertEquals(16, TherianWorldGenPlugin.nearestChunkBoundary(9));
        assertEquals(0, TherianWorldGenPlugin.nearestChunkBoundary(-1));
        assertEquals(-16, TherianWorldGenPlugin.nearestChunkBoundary(-8));
        assertEquals(-16, TherianWorldGenPlugin.nearestChunkBoundary(-9));
        assertEquals(Integer.MIN_VALUE,
                TherianWorldGenPlugin.nearestChunkBoundary(Integer.MIN_VALUE));
        assertEquals(2_147_483_632,
                TherianWorldGenPlugin.nearestChunkBoundary(Integer.MAX_VALUE));
        assertEquals(2_147_483_632,
                TherianWorldGenPlugin.nearestChunkBoundary(Integer.MAX_VALUE - 6));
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
    void naturalSpawnValidationRejectsWaterOutOfRasterAndInsufficientHeadroom() throws IOException {
        World world = testWorld();
        TherianChunkGenerator generator = new TherianChunkGenerator(WorldGenData.load(writeTerrainBundle()));
        TherianChunkGenerator highTerrain = new TherianChunkGenerator(
                WorldGenData.load(writeTerrainBundle(true)));

        assertTrue(generator.canSpawn(world, 5, 5));
        assertFalse(generator.canSpawn(world, 0, 0));
        assertFalse(generator.canSpawn(world, 6, 5));
        assertFalse(generator.canSpawn(world, 7, 5));
        assertFalse(generator.canSpawn(world, -1, 5));
        // Ground at Y=318 leaves only one in-world block below maxY=320.
        assertFalse(highTerrain.canSpawn(world, 8, 8));
    }

    private WorldInfo testWorldInfo(int minHeight, int maxHeight) {
        return (WorldInfo) Proxy.newProxyInstance(WorldInfo.class.getClassLoader(),
                new Class<?>[] {WorldInfo.class},
                (proxy, method, args) -> switch (method.getName()) {
                    case "getMinHeight" -> minHeight;
                    case "getMaxHeight" -> maxHeight;
                    case "getEnvironment" -> World.Environment.NORMAL;
                    default -> null;
                });
    }

    private World testWorld() {
        return testWorld(-64, 320);
    }

    private World testWorld(int minHeight, int maxHeight) {
        return (World) Proxy.newProxyInstance(World.class.getClassLoader(),
                new Class<?>[] {World.class},
                (proxy, method, args) -> switch (method.getName()) {
                    case "getMinHeight" -> minHeight;
                    case "getMaxHeight" -> maxHeight;
                    case "getEnvironment" -> World.Environment.NORMAL;
                    default -> null;
                });
    }

    @Test
    void fixedSpawnFallsBackWhenActualWorldCannotContainPlayer() throws IOException {
        TherianChunkGenerator generator = new TherianChunkGenerator(WorldGenData.load(writeTerrainBundle()));

        assertEquals(84.0, generator.getFixedSpawnLocation(testWorld(-64, 320), new Random(1)).getY());
        assertNull(generator.getFixedSpawnLocation(testWorld(-64, 80), new Random(1)));
    }

    @Test
    void terrainAndSpawnStayAboveBedrockWhenPaperMinimumHeightDiffers() throws IOException {
        TherianChunkGenerator generator = new TherianChunkGenerator(WorldGenData.load(writeTerrainBundle()));
        WorldInfo shiftedWorldInfo = testWorldInfo(80, 320);
        World shiftedWorld = testWorld(80, 320);

        // The source ocean floor is Y=53, below this world's five-block foundation.
        // The generator raises it to Y=85 and keeps the water column above it.
        assertEquals(84, generator.getBaseHeight(
                shiftedWorldInfo, new Random(1), 0, 0, HeightMap.OCEAN_FLOOR));
        assertEquals(86, generator.getBaseHeight(
                shiftedWorldInfo, new Random(1), 0, 0, HeightMap.WORLD_SURFACE));

        // The source spawn is Y=83, so it must not be placed inside the bedrock band.
        assertFalse(generator.canSpawn(shiftedWorld, 5, 5));
        assertNull(generator.getFixedSpawnLocation(shiftedWorld, new Random(1)));
    }

    @Test
    void bedrockReplacesVanillaLayerWithOneToFourDeterministicLayers() throws IOException {
        TherianChunkGenerator generator = new TherianChunkGenerator(WorldGenData.load(writeTerrainBundle()));
        Material[][][] firstPass = vanillaBedrockBlocks();
        Material[][][] secondPass = vanillaBedrockBlocks();

        generator.generateBedrock(testWorldInfo(-64, 320), new Random(7123), 0, 0, bedrockChunk(firstPass));
        generator.generateBedrock(testWorldInfo(-64, 320), new Random(7123), 0, 0, bedrockChunk(secondPass));

        for (int z = 0; z < 16; z++) {
            for (int x = 0; x < 16; x++) {
                int layers = 0;
                while (layers < 4 && firstPass[z][x][layers] == Material.BEDROCK) {
                    layers++;
                }
                assertTrue(layers >= 1 && layers <= 4);
                for (int depth = layers; depth < 5; depth++) {
                    assertEquals(Material.STONE, firstPass[z][x][depth],
                            "stone foundation must immediately follow bedrock");
                }
                assertArrayEquals(firstPass[z][x], secondPass[z][x]);
            }
        }
    }

    @Test
    void surfaceTreeGenerationIsRepeatableForTheSameChunkSeed() throws IOException {
        TherianChunkGenerator generator = new TherianChunkGenerator(
                WorldGenData.load(writeTerrainBundle(false, true)));
        java.util.Map<String, Material> first = new java.util.HashMap<>();
        java.util.Map<String, Material> second = new java.util.HashMap<>();

        generator.generateSurface(testWorldInfo(-64, 320), new Random(7123), 0, 0, surfaceChunk(first));
        generator.generateSurface(testWorldInfo(-64, 320), new Random(7123), 0, 0, surfaceChunk(second));

        assertEquals(first, second);
        assertTrue(first.values().stream().anyMatch(Material.SPRUCE_LOG::equals));
        assertTrue(first.values().stream().anyMatch(Material.SPRUCE_LEAVES::equals));
        assertTrue(first.keySet().stream().allMatch(key -> {
            String[] coordinates = key.split(",");
            int x = Integer.parseInt(coordinates[0]);
            int z = Integer.parseInt(coordinates[2]);
            return x >= 0 && x < 16 && z >= 0 && z < 16;
        }));
    }

    @Test
    void chunkGenerationCallbacksAreSafeAcrossConcurrentCallers() throws Exception {
        Path bundle = writeTerrainBundle(false, true);
        TherianChunkGenerator generator = new TherianChunkGenerator(WorldGenData.load(bundle));
        ExecutorService workers = Executors.newFixedThreadPool(4);
        try {
            List<Future<java.util.Map<String, Material>>> tasks = new ArrayList<>();
            for (int worker = 0; worker < 4; worker++) {
                tasks.add(workers.submit(() -> {
                    java.util.Map<String, Material> blocks = new java.util.HashMap<>();
                    generator.generateNoise(testWorldInfo(-64, 320), new Random(101), 0, 0, surfaceChunk(blocks));
                    generator.generateSurface(testWorldInfo(-64, 320), new Random(202), 0, 0, surfaceChunk(blocks));
                    generator.generateBedrock(testWorldInfo(-64, 320), new Random(303), 0, 0, surfaceChunk(blocks));
                    return blocks;
                }));
            }
            java.util.Map<String, Material> expected = tasks.get(0).get();
            for (int worker = 1; worker < tasks.size(); worker++) {
                assertEquals(expected, tasks.get(worker).get());
            }
        } finally {
            workers.shutdownNow();
        }
    }

    @Test
    void chunkGenerationResumesAtBedrockStageWithTheSameFinalBlocks() throws IOException {
        Path bundle = writeTerrainBundle(false, true);
        TherianChunkGenerator uninterrupted = new TherianChunkGenerator(WorldGenData.load(bundle));
        java.util.Map<String, Material> uninterruptedBlocks = new java.util.HashMap<>();
        uninterrupted.generateNoise(testWorldInfo(-64, 320), new Random(101), 0, 0, surfaceChunk(uninterruptedBlocks));
        uninterrupted.generateSurface(testWorldInfo(-64, 320), new Random(202), 0, 0, surfaceChunk(uninterruptedBlocks));
        uninterrupted.generateBedrock(testWorldInfo(-64, 320), new Random(303), 0, 0, surfaceChunk(uninterruptedBlocks));

        // Simulate a server restart after the surface stage: persisted blocks remain,
        // but the generator instance and the later-stage execution are recreated.
        TherianChunkGenerator resumed = new TherianChunkGenerator(WorldGenData.load(bundle));
        java.util.Map<String, Material> resumedBlocks = new java.util.HashMap<>();
        resumed.generateNoise(testWorldInfo(-64, 320), new Random(101), 0, 0, surfaceChunk(resumedBlocks));
        resumed.generateSurface(testWorldInfo(-64, 320), new Random(202), 0, 0, surfaceChunk(resumedBlocks));
        resumed = new TherianChunkGenerator(WorldGenData.load(bundle));
        resumed.generateBedrock(testWorldInfo(-64, 320), new Random(303), 0, 0, surfaceChunk(resumedBlocks));

        assertEquals(uninterruptedBlocks, resumedBlocks);
        assertEquals(Material.GRASS_BLOCK, uninterruptedBlocks.get("8,83,8"));
        assertEquals(Material.SPRUCE_LOG, uninterruptedBlocks.get("8,84,8"));
        assertTrue(uninterruptedBlocks.values().stream().anyMatch(Material.SPRUCE_LEAVES::equals));
        for (int z = 0; z < 16; z++) {
            for (int x = 0; x < 16; x++) {
                int bedrockLayers = 0;
                while (bedrockLayers < 4
                        && uninterruptedBlocks.get(x + "," + (-64 + bedrockLayers) + "," + z)
                        == Material.BEDROCK) {
                    bedrockLayers++;
                }
                assertTrue(bedrockLayers >= 1 && bedrockLayers <= 4);
                for (int depth = bedrockLayers; depth < 5; depth++) {
                    assertEquals(Material.STONE,
                            uninterruptedBlocks.get(x + "," + (-64 + depth) + "," + z));
                }
            }
        }
    }

    private ChunkGenerator.ChunkData surfaceChunk(java.util.Map<String, Material> blocks) {
        return (ChunkGenerator.ChunkData) Proxy.newProxyInstance(
                ChunkGenerator.ChunkData.class.getClassLoader(),
                new Class<?>[] {ChunkGenerator.ChunkData.class},
                (proxy, method, args) -> {
                    if (method.getName().equals("getMinHeight")) return -64;
                    if (method.getName().equals("getMaxHeight")) return 320;
                    if (method.getName().equals("setBlock")) {
                        String key = args[0] + "," + args[1] + "," + args[2];
                        blocks.put(key, (Material) args[3]);
                        return null;
                    }
                    if (method.getName().equals("setRegion")) {
                        for (int y = (int) args[1]; y < (int) args[4]; y++) {
                            for (int z = (int) args[2]; z < (int) args[5]; z++) {
                                for (int x = (int) args[0]; x < (int) args[3]; x++) {
                                    blocks.put(x + "," + y + "," + z, (Material) args[6]);
                                }
                            }
                        }
                        return null;
                    }
                    if (method.getName().equals("getType")) {
                        String key = args[0] + "," + args[1] + "," + args[2];
                        return blocks.getOrDefault(key, Material.AIR);
                    }
                    return null;
                });
    }

    private Material[][][] vanillaBedrockBlocks() {
        Material[][][] blocks = new Material[16][16][5];
        for (int z = 0; z < 16; z++) {
            for (int x = 0; x < 16; x++) {
                java.util.Arrays.fill(blocks[z][x], Material.BEDROCK);
            }
        }
        return blocks;
    }

    private ChunkGenerator.ChunkData bedrockChunk(Material[][][] blocks) {
        return (ChunkGenerator.ChunkData) Proxy.newProxyInstance(
                ChunkGenerator.ChunkData.class.getClassLoader(),
                new Class<?>[] {ChunkGenerator.ChunkData.class},
                (proxy, method, args) -> {
                    if (method.getName().equals("getMinHeight")) return -64;
                    if (method.getName().equals("getMaxHeight")) return 320;
                    if (method.getName().equals("setBlock")) {
                        int y = (int) args[1];
                        if (y < -64 || y > -60) {
                            throw new AssertionError("Bedrock callback escaped the vanilla bottom layer: " + y);
                        }
                        blocks[(int) args[2]][(int) args[0]][y + 64] = (Material) args[3];
                    }
                    return null;
                });
    }

    @Test
    void rejectsWorldWithInsufficientOverlappingVerticalRange() throws IOException {
        TherianChunkGenerator generator = new TherianChunkGenerator(WorldGenData.load(writeTerrainBundle()));
        WorldInfo narrowWorld = testWorldInfo(-64, -62);
        World narrowWorldInstance = testWorld(-64, -62);
        ChunkGenerator.ChunkData narrowChunk = (ChunkGenerator.ChunkData) Proxy.newProxyInstance(
                ChunkGenerator.ChunkData.class.getClassLoader(),
                new Class<?>[] {ChunkGenerator.ChunkData.class},
                (proxy, method, args) -> switch (method.getName()) {
                    case "getMinHeight" -> -64;
                    case "getMaxHeight" -> -62;
                    default -> null;
                });

        assertThrows(IllegalStateException.class,
                () -> generator.generateNoise(narrowWorld, new Random(1), 0, 0, narrowChunk));
        assertThrows(IllegalStateException.class,
                () -> generator.generateSurface(narrowWorld, new Random(1), 0, 0, narrowChunk));
        assertThrows(IllegalStateException.class,
                () -> generator.getBaseHeight(narrowWorld, new Random(1), 5, 5, HeightMap.WORLD_SURFACE));
        assertFalse(generator.canSpawn(narrowWorldInstance, 5, 5));
        assertNull(generator.getFixedSpawnLocation(narrowWorldInstance, new Random(1)));
    }

    @Test
    void noiseStageWritesTheBlockImmediatelyBelowTheFutureSurface() throws IOException {
        TherianChunkGenerator generator = new TherianChunkGenerator(WorldGenData.load(writeTerrainBundle()));
        List<int[]> regions = new ArrayList<>();
        ChunkGenerator.ChunkData chunkData = (ChunkGenerator.ChunkData) Proxy.newProxyInstance(
                ChunkGenerator.ChunkData.class.getClassLoader(),
                new Class<?>[] {ChunkGenerator.ChunkData.class},
                (proxy, method, args) -> {
                    if (method.getName().equals("getMinHeight")) return -64;
                    if (method.getName().equals("getMaxHeight")) return 320;
                    if (method.getName().equals("setRegion")) {
                        regions.add(new int[] {
                                (int) args[0], (int) args[1], (int) args[2],
                                (int) args[3], (int) args[4], (int) args[5]
                        });
                    }
                    return null;
                });

        generator.generateNoise(testWorldInfo(-64, 320), new Random(1), 0, 0, chunkData);

        assertTrue(regions.stream().anyMatch(region ->
                region[0] == 5 && region[2] == 5
                        && region[3] == 6 && region[5] == 6
                        && region[1] == -63 && region[4] == 83));
        assertEquals(82, generator.getBaseHeight(
                testWorldInfo(-64, 320), new Random(1), 5, 5, HeightMap.WORLD_SURFACE));
    }

    @Test
    void noiseStageKeepsHighFreshwaterInsideExclusiveWorldCeiling() throws IOException {
        TherianChunkGenerator generator = new TherianChunkGenerator(
                WorldGenData.load(writeTerrainBundle(true)));
        List<int[]> regions = new ArrayList<>();
        ChunkGenerator.ChunkData chunkData = (ChunkGenerator.ChunkData) Proxy.newProxyInstance(
                ChunkGenerator.ChunkData.class.getClassLoader(),
                new Class<?>[] {ChunkGenerator.ChunkData.class},
                (proxy, method, args) -> {
                    if (method.getName().equals("getMinHeight")) return -64;
                    if (method.getName().equals("getMaxHeight")) return 100;
                    if (method.getName().equals("setRegion")) {
                        regions.add(new int[] {
                                (int) args[0], (int) args[1], (int) args[2],
                                (int) args[3], (int) args[4], (int) args[5]
                        });
                    }
                    return null;
                });

        generator.generateNoise(testWorldInfo(-64, 320), new Random(1), 0, 0, chunkData);

        assertTrue(regions.stream().allMatch(region -> region[4] <= 100));
        assertTrue(regions.stream().anyMatch(region ->
                region[0] == 6 && region[2] == 5
                        && region[3] == 7 && region[5] == 6
                        && region[1] == 99 && region[4] == 100));
    }

    @Test
    void vanillaGenerationStagesRemainDisabled() throws IOException {
        TherianChunkGenerator generator = new TherianChunkGenerator(WorldGenData.load(writeTerrainBundle()));

        assertFalse(generator.shouldGenerateNoise());
        assertFalse(generator.shouldGenerateSurface());
        assertFalse(generator.shouldGenerateCaves());
        assertFalse(generator.shouldGenerateDecorations());
        assertFalse(generator.shouldGenerateMobs());
        assertFalse(generator.shouldGenerateStructures());
    }

    @Test
    void baseHeightUsesActualPaperWorldVerticalBounds() throws IOException {
        TherianChunkGenerator generator = new TherianChunkGenerator(WorldGenData.load(writeTerrainBundle(true)));
        WorldInfo shortWorld = testWorldInfo(-64, 100);
        WorldInfo shallowWorld = testWorldInfo(-64, 60);

        // The bundle's high terrain at Y=318 is clamped to Y=98, leaving Y=99 clear.
        assertEquals(97, generator.getBaseHeight(
                shortWorld, new Random(1), 8, 8, HeightMap.WORLD_SURFACE));
        // The ocean water surface at Y=63 is clipped to the last valid block Y=59.
        assertEquals(59, generator.getBaseHeight(
                shallowWorld, new Random(1), 0, 0, HeightMap.WORLD_SURFACE));
        assertEquals(52, generator.getBaseHeight(
                shallowWorld, new Random(1), 0, 0, HeightMap.OCEAN_FLOOR));
        // A high riverbed must leave one valid water block below maxHeight.
        assertEquals(99, generator.getBaseHeight(
                shortWorld, new Random(1), 6, 5, HeightMap.WORLD_SURFACE));
        assertEquals(97, generator.getBaseHeight(
                shortWorld, new Random(1), 6, 5, HeightMap.OCEAN_FLOOR));
    }

    @Test
    void baseHeightAndBiomeReadsAreSafeAcrossConcurrentCallers() throws Exception {
        WorldGenData data = WorldGenData.load(writeTerrainBundle());
        TherianChunkGenerator generator = new TherianChunkGenerator(data);
        TherianBiomeProvider biomes = new TherianBiomeProvider(data);
        WorldInfo worldInfo = testWorldInfo(-64, 320);
        ExecutorService workers = Executors.newFixedThreadPool(4);
        try {
            Future<?>[] tasks = new Future<?>[4];
            for (int worker = 0; worker < tasks.length; worker++) {
                final int seed = worker;
                tasks[worker] = workers.submit(() -> {
                    Random random = new Random(seed);
                    for (int iteration = 0; iteration < 500; iteration++) {
                        assertEquals(52, generator.getBaseHeight(worldInfo, random, 0, 0, HeightMap.OCEAN_FLOOR));
                        assertEquals(63, generator.getBaseHeight(worldInfo, random, 0, 0, HeightMap.WORLD_SURFACE));
                        assertEquals(82, generator.getBaseHeight(worldInfo, random, 5, 5, HeightMap.WORLD_SURFACE));
                        assertEquals(88, generator.getBaseHeight(worldInfo, random, 6, 5, HeightMap.MOTION_BLOCKING));
                        assertEquals(Biome.OCEAN, biomes.getBiome(null, 0, 53, 0));
                        assertEquals(Biome.TAIGA, biomes.getBiome(null, 5, 83, 5));
                    }
                });
            }
            for (Future<?> task : tasks) task.get();
        } finally {
            workers.shutdownNow();
        }
    }

    @Test
    void baseHeightHonorsAllPaperHeightMapsForOceanLandRiverAndLake() throws IOException {
        TherianChunkGenerator generator = new TherianChunkGenerator(WorldGenData.load(writeTerrainBundle()));
        Random random = new Random(1);
        WorldInfo worldInfo = testWorldInfo(-64, 320);

        // At the noise stage, stone ends one block below the future terrain surface.
        // Ocean-floor maps exclude fluid; surface and motion-blocking maps include it.
        assertEquals(52, generator.getBaseHeight(testWorldInfo(-64, 320), random, 0, 0, HeightMap.OCEAN_FLOOR));
        assertEquals(52, generator.getBaseHeight(testWorldInfo(-64, 320), random, 0, 0, HeightMap.OCEAN_FLOOR_WG));
        assertEquals(63, generator.getBaseHeight(testWorldInfo(-64, 320), random, 0, 0, HeightMap.WORLD_SURFACE));
        assertEquals(63, generator.getBaseHeight(testWorldInfo(-64, 320), random, 0, 0, HeightMap.WORLD_SURFACE_WG));
        assertEquals(63, generator.getBaseHeight(testWorldInfo(-64, 320), random, 0, 0, HeightMap.MOTION_BLOCKING));
        assertEquals(63, generator.getBaseHeight(testWorldInfo(-64, 320), random, 0, 0, HeightMap.MOTION_BLOCKING_NO_LEAVES));

        // Dry land has stone up to groundY - 1 during noise generation.
        for (HeightMap map : HeightMap.values()) {
            assertEquals(82, generator.getBaseHeight(testWorldInfo(-64, 320), random, 5, 5, map));
        }

        // Freshwater is represented as water over land: ocean-floor maps use
        // the noise-stage stone bed, while other maps include the water surface.
        assertEquals(82, generator.getBaseHeight(testWorldInfo(-64, 320), random, 6, 5, HeightMap.OCEAN_FLOOR));
        assertEquals(88, generator.getBaseHeight(testWorldInfo(-64, 320), random, 6, 5, HeightMap.WORLD_SURFACE));
        assertEquals(82, generator.getBaseHeight(testWorldInfo(-64, 320), random, 7, 5, HeightMap.OCEAN_FLOOR_WG));
        assertEquals(87, generator.getBaseHeight(testWorldInfo(-64, 320), random, 7, 5, HeightMap.MOTION_BLOCKING));
    }

    private Path writeTerrainBundle() throws IOException {
        return writeTerrainBundle(false);
    }

    private Path writeTerrainBundle(boolean includeHighGround) throws IOException {
        return writeTerrainBundle(includeHighGround, false);
    }

    private Path writeTerrainBundle(boolean includeHighGround, boolean includeTree) throws IOException {
        Path file = directory.resolve(includeHighGround ? "terrain-high.bundle" : "terrain.bundle");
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
                    boolean highCell = includeHighGround
                            && ((x == 8 && z == 8) || (river && x == 6 && z == 5));
                    short ground = (short) (ocean ? -10 : highCell ? 255 : 20);
                    short water = (short) (ocean ? 0 : river ? (includeHighGround ? 256 : 25)
                            : lake ? 24 : Short.MIN_VALUE);
                    boolean tree = includeTree && x == 8 && z == 8;
                    int flags = ocean ? WorldGenData.FLAG_WATER : WorldGenData.FLAG_LAND;
                    if (river) flags |= WorldGenData.FLAG_WATER | WorldGenData.FLAG_RIVER;
                    if (lake) flags |= WorldGenData.FLAG_WATER | WorldGenData.FLAG_LAKE;
                    if (tree) flags |= WorldGenData.FLAG_TREE;
                    out.writeShort(ground);
                    out.writeShort(water);
                    out.writeByte(ocean ? 0 : 1);
                    out.writeByte(flags);
                    out.writeByte(tree ? 1 : 0);
                    out.writeByte(0);
                }
            }
        }
        return file;
    }
}
