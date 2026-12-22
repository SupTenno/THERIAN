package net.therian.worldgen;

import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.generator.BiomeProvider;
import org.bukkit.generator.ChunkGenerator;
import org.bukkit.generator.WorldInfo;
import org.jetbrains.annotations.NotNull;

import java.io.IOException;
import java.nio.file.Path;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.Random;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

final class TherianChunkGenerator extends ChunkGenerator {
    private final WorldGenData data;
    private final TherianBiomeProvider biomeProvider;
    private final Path worldContainer;
    private final byte[] bundleDigest;
    private final Map<String, BasicFileAttributes> pinnedWorlds = new ConcurrentHashMap<>();
    private final Object pinLock = new Object();

    TherianChunkGenerator(WorldGenData data, Path worldContainer, byte[] bundleDigest) {
        this.data = data;
        this.biomeProvider = new TherianBiomeProvider(data);
        this.worldContainer = worldContainer.toAbsolutePath().normalize();
        this.bundleDigest = bundleDigest.clone();
    }

    void pinWorld(String worldName) {
        try {
            Path worldFolder = TerrainBundlePin.resolveWorldFolder(worldContainer, worldName);
            BasicFileAttributes pinnedFolder = pinnedWorlds.get(worldName);
            if (pinnedFolder != null && TerrainBundlePin.isSameWorldFolder(worldFolder, pinnedFolder)) {
                return;
            }
            synchronized (pinLock) {
                worldFolder = TerrainBundlePin.resolveWorldFolder(worldContainer, worldName);
                pinnedFolder = pinnedWorlds.get(worldName);
                if (pinnedFolder != null && TerrainBundlePin.isSameWorldFolder(worldFolder, pinnedFolder)) {
                    return;
                }
                TerrainBundlePin.verifyOrCreate(worldFolder, bundleDigest);
                pinnedWorlds.put(worldName,
                        java.nio.file.Files.readAttributes(worldFolder, BasicFileAttributes.class,
                                java.nio.file.LinkOption.NOFOLLOW_LINKS));
            }
        } catch (IOException exception) {
            throw new IllegalStateException(
                    "Cannot verify terrain bundle pin for world '" + worldName + "'", exception);
        }
    }

    static void validateEnvironment(World.Environment environment) {
        if (environment != World.Environment.NORMAL) {
            throw new IllegalStateException("THERIAN terrain bundle supports NORMAL worlds only");
        }
    }

    @Override public boolean shouldGenerateNoise() { return false; }
    @Override public boolean shouldGenerateSurface() { return false; }
    @Override public boolean shouldGenerateCaves() { return false; }
    @Override public boolean shouldGenerateDecorations() { return false; }
    @Override public boolean shouldGenerateMobs() { return false; }
    @Override public boolean shouldGenerateStructures() { return false; }

    @Override
    public void generateNoise(@NotNull WorldInfo worldInfo, @NotNull Random random,
                              int chunkX, int chunkZ, @NotNull ChunkData chunkData) {
        validateEnvironment(worldInfo.getEnvironment());
        pinWorld(worldInfo.getName());
        validateGenerationHeightBounds(data.minY(), data.maxY(),
                chunkData.getMinHeight(), chunkData.getMaxHeight());
        int minY = Math.max(chunkData.getMinHeight(), data.minY());
        int maxY = Math.min(chunkData.getMaxHeight(), data.maxY());
        for (int z = 0; z < 16; z++) {
            for (int x = 0; x < 16; x++) {
                int worldX = chunkX * 16 + x;
                int worldZ = chunkZ * 16 + z;
                int groundY = clamp(data.seaLevel() + data.groundAt(worldX, worldZ), minY + 1, maxY - 1);
                if (groundY > minY + 1) {
                    chunkData.setRegion(x, minY + 1, z, x + 1, groundY, z + 1, Material.STONE);
                }
                int flags = data.flagsAt(worldX, worldZ);
                if ((flags & WorldGenData.FLAG_WATER) != 0) {
                    int waterY = clamp(data.seaLevel() + data.waterAt(worldX, worldZ), groundY + 1, maxY - 1);
                    chunkData.setRegion(x, groundY + 1, z, x + 1, waterY + 1, z + 1, Material.WATER);
                }
            }
        }
    }

    @Override
    public void generateSurface(@NotNull WorldInfo worldInfo, @NotNull Random random,
                                int chunkX, int chunkZ, @NotNull ChunkData chunkData) {
        validateEnvironment(worldInfo.getEnvironment());
        pinWorld(worldInfo.getName());
        validateGenerationHeightBounds(data.minY(), data.maxY(),
                chunkData.getMinHeight(), chunkData.getMaxHeight());
        int minY = Math.max(chunkData.getMinHeight(), data.minY());
        int maxY = Math.min(chunkData.getMaxHeight(), data.maxY());
        for (int z = 0; z < 16; z++) {
            for (int x = 0; x < 16; x++) {
                int worldX = chunkX * 16 + x;
                int worldZ = chunkZ * 16 + z;
                int groundY = clamp(data.seaLevel() + data.groundAt(worldX, worldZ), minY + 1, maxY - 1);
                int flags = data.flagsAt(worldX, worldZ);
                boolean wet = (flags & WorldGenData.FLAG_WATER) != 0;
                int biome = data.biomeAt(worldX, worldZ);
                Material top = surfaceMaterial(biome, wet);
                Material filler = wet ? (biome == 7 ? Material.SAND : Material.GRAVEL) : Material.DIRT;
                chunkData.setBlock(x, groundY, z, top);
                for (int depth = 1; depth <= 3 && groundY - depth > minY; depth++) {
                    chunkData.setBlock(x, groundY - depth, z, filler);
                }
                // ChunkData only accepts local X/Z coordinates in [0, 15].
                // A two-block canopy must fit completely inside this chunk.
                if ((flags & WorldGenData.FLAG_TREE) != 0 && !wet && treeCanopyFitsChunk(x, z)) {
                    placeTree(chunkData, x, groundY + 1, z, data.treeSpeciesAt(worldX, worldZ), random, maxY);
                }
            }
        }
    }

    @Override
    public void generateBedrock(@NotNull WorldInfo worldInfo, @NotNull Random random,
                                int chunkX, int chunkZ, @NotNull ChunkData chunkData) {
        validateEnvironment(worldInfo.getEnvironment());
        pinWorld(worldInfo.getName());
        int minY = chunkData.getMinHeight();
        for (int z = 0; z < 16; z++) {
            for (int x = 0; x < 16; x++) {
                int layers = 1 + random.nextInt(4);
                for (int depth = 0; depth < layers && minY + depth < chunkData.getMaxHeight(); depth++) {
                    chunkData.setBlock(x, minY + depth, z, Material.BEDROCK);
                }
            }
        }
    }

    @Override
    public int getBaseHeight(@NotNull WorldInfo worldInfo, @NotNull Random random,
                             int x, int z, @NotNull org.bukkit.HeightMap heightMap) {
        validateEnvironment(worldInfo.getEnvironment());
        validateGenerationHeightBounds(data.minY(), data.maxY(),
                worldInfo.getMinHeight(), worldInfo.getMaxHeight());
        return baseHeightAt(data, x, z, heightMap);
    }

    static int baseHeightAt(WorldGenData data, int x, int z, org.bukkit.HeightMap heightMap) {
        int groundY = data.seaLevel() + data.groundAt(x, z) - 1;
        int flags = data.flagsAt(x, z);
        return switch (heightMap) {
            case OCEAN_FLOOR, OCEAN_FLOOR_WG -> groundY;
            case WORLD_SURFACE, WORLD_SURFACE_WG, MOTION_BLOCKING, MOTION_BLOCKING_NO_LEAVES ->
                    (flags & WorldGenData.FLAG_WATER) != 0
                            ? data.seaLevel() + data.waterAt(x, z)
                            : groundY;
        };
    }

    @Override
    public BiomeProvider getDefaultBiomeProvider(@NotNull WorldInfo worldInfo) {
        validateEnvironment(worldInfo.getEnvironment());
        return biomeProvider;
    }

    @Override
    public boolean canSpawn(@NotNull World world, int x, int z) {
        validateEnvironment(world.getEnvironment());
        int flags = data.flagsAt(x, z);
        return (flags & WorldGenData.FLAG_LAND) != 0
                && (flags & (WorldGenData.FLAG_WATER | WorldGenData.FLAG_TREE)) == 0;
    }

    @Override
    public Location getFixedSpawnLocation(@NotNull World world, @NotNull Random random) {
        validateEnvironment(world.getEnvironment());
        validateSpawnHeight(data.spawnGroundY(), world.getMinHeight(), world.getMaxHeight());
        return new Location(world, data.worldSpawnX() + 0.5,
                data.spawnGroundY() + 1.0, data.worldSpawnZ() + 0.5);
    }

    static void validateSpawnHeight(int groundY, int worldMinY, int worldMaxY) {
        long feetY = (long) groundY + 1L;
        long headY = feetY + 1L;
        if (groundY < worldMinY || headY >= worldMaxY) {
            throw new IllegalStateException("Terrain spawn column does not fit inside the world height range");
        }
    }

    static void validateGenerationHeightBounds(int dataMinY, int dataMaxY,
                                               int chunkMinY, int chunkMaxY) {
        int minY = Math.max(dataMinY, chunkMinY);
        int maxY = Math.min(dataMaxY, chunkMaxY);
        if ((long) maxY - minY < 3L) {
            throw new IllegalStateException("Chunk height range does not overlap terrain bundle "
                    + "with enough room for a ground block");
        }
    }

    static boolean treeCanopyFitsChunk(int x, int z) {
        return x >= 2 && x <= 13 && z >= 2 && z <= 13;
    }

    private static Material surfaceMaterial(int biome, boolean wet) {
        if (wet) return biome == 7 ? Material.SAND : Material.GRAVEL;
        return switch (biome) {
            case 6 -> Material.STONE;
            case 7 -> Material.SAND;
            default -> Material.GRASS_BLOCK;
        };
    }

    private static void placeTree(ChunkData chunk, int x, int baseY, int z,
                                  int species, Random random, int maxY) {
        Material log = switch (species) {
            case 1 -> Material.SPRUCE_LOG;
            case 3 -> Material.BIRCH_LOG;
            default -> Material.OAK_LOG;
        };
        Material leaves = switch (species) {
            case 1 -> Material.SPRUCE_LEAVES;
            case 3 -> Material.BIRCH_LEAVES;
            default -> Material.OAK_LEAVES;
        };
        int trunk = 4 + random.nextInt(2);
        if (baseY + trunk + 2 >= maxY) return;
        for (int y = 0; y < trunk; y++) chunk.setBlock(x, baseY + y, z, log);
        for (int layer = 0; layer < 3; layer++) {
            int radius = layer == 2 ? 1 : 2;
            int y = baseY + trunk - 2 + layer;
            for (int dz = -radius; dz <= radius; dz++) {
                for (int dx = -radius; dx <= radius; dx++) {
                    if (Math.abs(dx) == radius && Math.abs(dz) == radius && random.nextBoolean()) continue;
                    if (chunk.getType(x + dx, y, z + dz).isAir()) {
                        chunk.setBlock(x + dx, y, z + dz, leaves);
                    }
                }
            }
        }
        chunk.setBlock(x, baseY + trunk + 1, z, leaves);
    }

    private static int clamp(int value, int min, int max) {
        return Math.max(min, Math.min(max, value));
    }
}
