package net.therian.worldgen;

import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.generator.BiomeProvider;
import org.bukkit.generator.ChunkGenerator;
import org.bukkit.generator.WorldInfo;
import org.jetbrains.annotations.NotNull;

import java.util.Random;

final class TherianChunkGenerator extends ChunkGenerator {
    private final WorldGenData data;
    private final TherianBiomeProvider biomeProvider;

    TherianChunkGenerator(WorldGenData data) {
        this.data = data;
        this.biomeProvider = new TherianBiomeProvider(data);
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
        int minY = Math.max(chunkData.getMinHeight(), data.minY());
        int maxY = Math.min(chunkData.getMaxHeight(), data.maxY());
        validateVerticalRange(minY, maxY);
        for (int z = 0; z < 16; z++) {
            for (int x = 0; x < 16; x++) {
                int worldX = chunkX * 16 + x;
                int worldZ = chunkZ * 16 + z;
                int groundY = groundY(worldX, worldZ, minY, maxY);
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
        int minY = Math.max(chunkData.getMinHeight(), data.minY());
        int maxY = Math.min(chunkData.getMaxHeight(), data.maxY());
        validateVerticalRange(minY, maxY);
        for (int z = 0; z < 16; z++) {
            for (int x = 0; x < 16; x++) {
                int worldX = chunkX * 16 + x;
                int worldZ = chunkZ * 16 + z;
                int groundY = groundY(worldX, worldZ, minY, maxY);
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
        int minY = chunkData.getMinHeight();
        int maxY = chunkData.getMaxHeight();
        // Replace Paper's prefilled vanilla bedrock profile with solid stone,
        // then place the THERIAN bedrock layers. Never leave air pockets below terrain.
        int vanillaBedrockDepth = Math.min(5, maxY - minY);
        for (int z = 0; z < 16; z++) {
            for (int x = 0; x < 16; x++) {
                for (int depth = 0; depth < vanillaBedrockDepth; depth++) {
                    chunkData.setBlock(x, minY + depth, z, Material.STONE);
                }
                int layers = 1 + random.nextInt(4);
                for (int depth = 0; depth < layers && minY + depth < maxY; depth++) {
                    chunkData.setBlock(x, minY + depth, z, Material.BEDROCK);
                }
            }
        }
    }

    @Override
    public int getBaseHeight(@NotNull WorldInfo worldInfo, @NotNull Random random,
                             int x, int z, @NotNull org.bukkit.HeightMap heightMap) {
        validateEnvironment(worldInfo.getEnvironment());
        int minY = Math.max(worldInfo.getMinHeight(), data.minY());
        int maxY = Math.min(worldInfo.getMaxHeight(), data.maxY());
        validateVerticalRange(minY, maxY);
        int groundY = groundY(x, z, minY, maxY);
        int flags = data.flagsAt(x, z);
        boolean hasWater = (flags & WorldGenData.FLAG_WATER) != 0;
        boolean solidFloor = heightMap == org.bukkit.HeightMap.OCEAN_FLOOR
                || heightMap == org.bukkit.HeightMap.OCEAN_FLOOR_WG;
        // Match generateNoise's clamped vertical range. Surface and filler blocks
        // are written later at groundY by generateSurface.
        if (solidFloor || !hasWater) {
            return groundY - 1;
        }
        return clamp(data.seaLevel() + data.waterAt(x, z), groundY + 1, maxY - 1);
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
        if ((flags & WorldGenData.FLAG_LAND) == 0
                || (flags & (WorldGenData.FLAG_WATER | WorldGenData.FLAG_TREE)) != 0) {
            return false;
        }
        int groundY = data.seaLevel() + data.groundAt(x, z);
        int minY = Math.max(world.getMinHeight(), data.minY());
        int maxY = Math.min(world.getMaxHeight(), data.maxY());
        if (!hasUsableVerticalRange(minY, maxY)) return false;
        // The spawn floor and both player-clearance blocks must fit inside the world.
        return groundY >= (long) minY + 5L && (long) groundY + 2L < maxY;
    }

    @Override
    public Location getFixedSpawnLocation(@NotNull World world, @NotNull Random random) {
        validateEnvironment(world.getEnvironment());
        int groundY = data.spawnGroundY();
        int minY = Math.max(world.getMinHeight(), data.minY());
        int maxY = Math.min(world.getMaxHeight(), data.maxY());
        if (!hasUsableVerticalRange(minY, maxY) || groundY < (long) minY + 5L || (long) groundY + 2L >= maxY) {
            return null;
        }
        return new Location(world, data.worldSpawnX() + 0.5,
                groundY + 1.0, data.worldSpawnZ() + 0.5);
    }

    private static boolean hasUsableVerticalRange(int minY, int maxY) {
        return (long) maxY - minY >= 8L;
    }

    private static void validateVerticalRange(int minY, int maxY) {
        if (!hasUsableVerticalRange(minY, maxY)) {
            throw new IllegalStateException("Terrain bundle and Paper world have fewer than eight overlapping vertical blocks for bedrock and terrain clearance: ["
                    + minY + "," + maxY + ")");
        }
    }

    private int groundY(int x, int z, int minY, int maxY) {
        // Keep at least one in-world air block above every terrain surface.
        int highestGroundY = maxY - 2;
        return clamp(data.seaLevel() + data.groundAt(x, z), minY + 5, highestGroundY);
    }

    static boolean treeCanopyFitsChunk(int x, int z) {
        return x >= 2 && x <= 13 && z >= 2 && z <= 13;
    }

    static Material surfaceMaterial(int biome, boolean wet) {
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
