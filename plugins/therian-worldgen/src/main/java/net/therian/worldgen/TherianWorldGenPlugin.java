package net.therian.worldgen;

import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.block.Biome;
import org.bukkit.World;
import org.bukkit.generator.ChunkGenerator;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.plugin.java.JavaPlugin;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.HexFormat;
import java.util.HashSet;
import java.util.Set;

public final class TherianWorldGenPlugin extends JavaPlugin {
    private WorldGenData data;
    private TherianChunkGenerator generator;
    private byte[] bundleDigest;

    @Override
    public void onEnable() {
        Path bundle = getDataFolder().toPath().resolve("terrain.bundle");
        if (!Files.isRegularFile(bundle, LinkOption.NOFOLLOW_LINKS)) {
            getLogger().warning("terrain.bundle отсутствует. Генератор будет недоступен до установки файла.");
            return;
        }
        try {
            loadBundle(bundle);
        } catch (IOException exception) {
            getLogger().severe("Не удалось прочитать terrain.bundle: " + exception.getMessage());
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        getLogger().info("THERIAN WorldGen загружен: " + data.width() + "x" + data.height()
                + ", spawn=" + data.worldSpawnX() + "," + data.worldSpawnZ()
                + ", terrain.bundle sha256=" + HexFormat.of().formatHex(bundleDigest));
    }

    private void loadBundle(Path path) throws IOException {
        byte[] expectedSha256 = TerrainBundleIntegrity.readExpectedDigest(path);
        data = WorldGenData.load(path, expectedSha256);
        bundleDigest = expectedSha256.clone();
        generator = new TherianChunkGenerator(data);
    }

    static boolean supportsGeneratorId(String id) {
        return id == null || id.isBlank() || id.equalsIgnoreCase("continent-01");
    }

    @Override
    public ChunkGenerator getDefaultWorldGenerator(String worldName, String id) {
        if (!supportsGeneratorId(id)) {
            getLogger().warning("Unknown generator id '" + id + "' for world '" + worldName + "'.");
            return null;
        }
        final Path worldFolder;
        try {
            worldFolder = resolveWorldFolder(Bukkit.getWorldContainer().toPath(), worldName);
        } catch (IOException exception) {
            throw new IllegalStateException("Cannot resolve THERIAN world folder '" + worldName + "'", exception);
        }

        if (generator == null) {
            Path bundle = getDataFolder().toPath().resolve("terrain.bundle");
            try {
                loadBundle(bundle);
            } catch (IOException exception) {
                throw new IllegalStateException("Cannot initialize THERIAN world generator", exception);
            }
        }
        try {
            Files.createDirectories(worldFolder);
            TerrainBundlePathSafety.rejectSymbolicLinks(worldFolder);
            TerrainBundlePin.verifyOrCreate(worldFolder, bundleDigest);
        } catch (IOException exception) {
            throw new IllegalStateException("Cannot pin THERIAN terrain bundle for world '" + worldName + "'", exception);
        }
        return generator;
    }

    static Path resolveWorldFolder(Path worldContainer, String worldName) throws IOException {
        if (worldContainer == null || worldName == null || worldName.isBlank()) {
            throw new IOException("World container and world name must be provided");
        }
        final Path name;
        try {
            name = Path.of(worldName);
        } catch (java.nio.file.InvalidPathException exception) {
            throw new IOException("World name is not a valid path component", exception);
        }
        if (name.isAbsolute() || name.getNameCount() != 1
                || !name.getFileName().toString().equals(worldName)) {
            throw new IOException("World name must be a single direct-child directory name");
        }

        Path container = worldContainer.toAbsolutePath().normalize();
        TerrainBundlePathSafety.rejectSymbolicLinks(container);
        if (!Files.isDirectory(container, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("World container must be an existing regular directory");
        }

        Path worldFolder = container.resolve(name).normalize();
        if (!container.equals(worldFolder.getParent())) {
            throw new IOException("World name must resolve to a direct child of the server world container");
        }
        TerrainBundlePathSafety.rejectSymbolicLinks(worldFolder);
        return worldFolder;
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        if (!command.getName().equalsIgnoreCase("therianworldgen")) return false;
        if (args.length != 1 || !args[0].equalsIgnoreCase("verify")) {
            sender.sendMessage("Использование: /therianworldgen verify");
            return true;
        }
        if (data == null) {
            sender.sendMessage("THERIAN WorldGen: terrain.bundle не загружен.");
            return true;
        }
        World world = Bukkit.getWorld("therian");
        if (world == null) {
            sender.sendMessage("Мир therian не загружен. Проверь bukkit.yml.");
            return true;
        }
        if (world.getMinHeight() != data.minY() || world.getMaxHeight() != data.maxY()) {
            sender.sendMessage("THERIAN WorldGen: диапазон высот мира не совпадает с terrain.bundle.");
            getLogger().severe("Worldgen verification failed: world height mismatch. bundle=["
                    + data.minY() + "," + data.maxY() + "), world=["
                    + world.getMinHeight() + "," + world.getMaxHeight() + ")");
            return true;
        }
        try {
            verifySpawn(world);
            verifyBedrock(world);
            verifyWaterSample(world, data.oceanSample(), "океан");
            verifyWaterSample(world, data.riverSample(), "река");
            verifyWaterSample(world, data.lakeSample(), "озеро");
            verifyTreeSample(world);
            GridResult grid = verifyGrid(world, 9);
            String summary = String.format(java.util.Locale.ROOT,
                    "Worldgen grid verification passed: points=%d, chunks=%d, elapsed_ms=%.1f, avg_chunk_access_ms=%.1f, max_chunk_access_ms=%.1f",
                    grid.points(), grid.chunks(), grid.elapsedNanos() / 1_000_000.0,
                    grid.chunks() == 0 ? 0.0 : grid.totalChunkNanos() / grid.chunks() / 1_000_000.0,
                    grid.maxChunkNanos() / 1_000_000.0);
            sender.sendMessage("THERIAN WorldGen: спавн, вода, дерево и сетка чанков проверены. " + summary);
            getLogger().info("Worldgen verification passed for Paper world 'therian'. " + summary);
        } catch (IllegalStateException exception) {
            sender.sendMessage("THERIAN WorldGen: ошибка проверки — " + exception.getMessage());
            getLogger().severe("Worldgen verification failed: " + exception.getMessage());
        }
        return true;
    }

    private void verifySpawn(World world) {
        int x = data.worldSpawnX();
        int z = data.worldSpawnZ();
        int y = data.spawnGroundY();
        world.getChunkAt(x >> 4, z >> 4);
        Material ground = world.getBlockAt(x, y, z).getType();
        Material head = world.getBlockAt(x, y + 1, z).getType();
        Material aboveHead = world.getBlockAt(x, y + 2, z).getType();
        if (!ground.isSolid() || !head.isAir() || !aboveHead.isAir()) {
            throw new IllegalStateException("spawn column is not safe for a two-block player hitbox at " + x + "," + z
                    + ": ground=" + ground + ", head=" + head + ", above=" + aboveHead);
        }
    }

    private void verifyBedrock(World world) {
        int minY = world.getMinHeight();
        if ((long) world.getMaxHeight() - minY < 8L) {
            throw new IllegalStateException("world is too short for the eight-block terrain, bedrock and spawn clearance");
        }
        int chunkX = Math.floorDiv(data.originX(), 16);
        int chunkZ = Math.floorDiv(data.originZ(), 16);
        int originX = chunkX * 16;
        int originZ = chunkZ * 16;
        world.getChunkAt(chunkX, chunkZ);
        for (int z = originZ; z < originZ + 16; z++) {
            for (int x = originX; x < originX + 16; x++) {
                int layers = 0;
                while (layers < 4
                        && world.getBlockAt(x, minY + layers, z).getType() == Material.BEDROCK) {
                    layers++;
                }
                if (layers == 0) {
                    throw new IllegalStateException("bedrock floor is missing at " + x + "," + minY + "," + z);
                }
                for (int depth = layers; depth < 5; depth++) {
                    Material foundation = world.getBlockAt(x, minY + depth, z).getType();
                    if (foundation != Material.STONE) {
                        throw new IllegalStateException("bedrock foundation is not solid stone at "
                                + x + "," + (minY + depth) + "," + z + ": " + foundation);
                    }
                }
            }
        }
    }

    private void verifyWaterColumn(World world, int x, int z, int groundY, int waterY, String label) {
        if (waterY <= groundY) {
            throw new IllegalStateException(label + " water surface is not above the terrain bed at " + x + "," + z);
        }
        for (int y = groundY + 1; y <= waterY; y++) {
            if (world.getBlockAt(x, y, z).getType() != Material.WATER) {
                throw new IllegalStateException(label + " water column has a gap at " + x + "," + y + "," + z);
            }
        }
    }

    private void verifyWaterSample(World world, int sample, String label) {
        if (sample < 0) throw new IllegalStateException("terrain bundle does not contain a " + label + " sample");
        int x = data.sampleX(sample);
        int z = data.sampleZ(sample);
        int groundY = data.seaLevel() + data.groundAt(x, z);
        int waterY = data.seaLevel() + data.waterAt(x, z);
        world.getChunkAt(x >> 4, z >> 4);
        verifyWaterColumn(world, x, z, groundY, waterY, label);
    }

    private void verifyTreeSample(World world) {
        int sample = data.treeSample();
        if (sample < 0) throw new IllegalStateException("terrain bundle has no tree candidate safely inside a chunk");
        int x = data.sampleX(sample);
        int z = data.sampleZ(sample);
        world.getChunkAt(x >> 4, z >> 4);
        int y = data.seaLevel() + data.groundAt(x, z) + 1;
        Material expected = switch (data.treeSpeciesAt(x, z)) {
            case 1 -> Material.SPRUCE_LOG;
            case 3 -> Material.BIRCH_LOG;
            default -> Material.OAK_LOG;
        };
        Material actual = world.getBlockAt(x, y, z).getType();
        if (actual != expected) {
            throw new IllegalStateException("tree trunk missing or incorrect at " + x + "," + y + "," + z
                    + ": expected " + expected + ", got " + actual);
        }

        Material expectedLeaves = switch (data.treeSpeciesAt(x, z)) {
            case 1 -> Material.SPRUCE_LEAVES;
            case 3 -> Material.BIRCH_LEAVES;
            default -> Material.OAK_LEAVES;
        };
        boolean canopyFound = false;
        for (int dy = 2; dy <= 7 && !canopyFound; dy++) {
            for (int dz = -2; dz <= 2 && !canopyFound; dz++) {
                for (int dx = -2; dx <= 2; dx++) {
                    if (world.getBlockAt(x + dx, y + dy, z + dz).getType() == expectedLeaves) {
                        canopyFound = true;
                        break;
                    }
                }
            }
        }
        if (!canopyFound) {
            throw new IllegalStateException("tree canopy missing at " + x + "," + y + "," + z
                    + ": expected " + expectedLeaves);
        }
    }

    private GridResult verifyGrid(World world, int divisions) {
        Set<Long> visitedChunks = new HashSet<>();
        long[] chunkTimings = new long[2];
        int points = 0;
        long started = System.nanoTime();
        for (int gz = 0; gz < divisions; gz++) {
            int z = data.originZ() + (int) Math.round((double) (data.height() - 1) * gz / (divisions - 1));
            for (int gx = 0; gx < divisions; gx++) {
                int x = data.originX() + (int) Math.round((double) (data.width() - 1) * gx / (divisions - 1));
                verifyPoint(world, x, z, visitedChunks, chunkTimings);
                points++;

                int boundaryX = nearestChunkBoundary(x);
                int boundaryZ = nearestChunkBoundary(z);
                verifyPoint(world, boundaryX - 1, z, visitedChunks, chunkTimings);
                verifyPoint(world, boundaryX, z, visitedChunks, chunkTimings);
                verifyPoint(world, x, boundaryZ - 1, visitedChunks, chunkTimings);
                verifyPoint(world, x, boundaryZ, visitedChunks, chunkTimings);
                points += 4;
            }
        }
        return new GridResult(points, visitedChunks.size(), System.nanoTime() - started, chunkTimings[0], chunkTimings[1]);
    }

    static boolean isAboveBedrockFoundation(int blockY, int minY) {
        return (long) blockY >= (long) minY + 5L;
    }

    static int nearestChunkBoundary(int coordinate) {
        int chunkBase = Math.floorDiv(coordinate, 16) * 16;
        return Math.floorMod(coordinate, 16) <= 8 ? chunkBase : chunkBase + 16;
    }

    private void verifyPoint(World world, int x, int z, Set<Long> visitedChunks, long[] chunkTimings) {
        int chunkX = x >> 4;
        int chunkZ = z >> 4;
        long key = ((long) chunkX << 32) ^ (chunkZ & 0xffffffffL);
        if (visitedChunks.add(key)) {
            long chunkStarted = System.nanoTime();
            world.getChunkAt(chunkX, chunkZ);
            long elapsed = System.nanoTime() - chunkStarted;
            chunkTimings[0] += elapsed;
            chunkTimings[1] = Math.max(chunkTimings[1], elapsed);
        }

        int groundY = data.seaLevel() + data.groundAt(x, z);
        int flags = data.flagsAt(x, z);
        boolean wet = (flags & WorldGenData.FLAG_WATER) != 0;
        int biomeCode = data.biomeAt(x, z);
        Material expectedSurface = TherianChunkGenerator.surfaceMaterial(biomeCode, wet);
        Material actualSurface = world.getBlockAt(x, groundY, z).getType();
        if (actualSurface != expectedSurface) {
            throw new IllegalStateException("surface mismatch at " + x + "," + groundY + "," + z
                    + ": expected " + expectedSurface + ", got " + actualSurface);
        }

        Material expectedFiller = wet ? (biomeCode == 7 ? Material.SAND : Material.GRAVEL) : Material.DIRT;
        for (int depth = 1; depth <= 3 && isAboveBedrockFoundation(groundY - depth, world.getMinHeight()); depth++) {
            Material actualFiller = world.getBlockAt(x, groundY - depth, z).getType();
            if (actualFiller != expectedFiller) {
                throw new IllegalStateException("subsurface mismatch at " + x + "," + (groundY - depth) + "," + z
                        + ": expected " + expectedFiller + ", got " + actualFiller);
            }
        }
        if (isAboveBedrockFoundation(groundY - 4, world.getMinHeight())) {
            Material actualStone = world.getBlockAt(x, groundY - 4, z).getType();
            if (actualStone != Material.STONE) {
                throw new IllegalStateException("stone foundation mismatch at " + x + "," + (groundY - 4) + "," + z
                        + ": expected STONE, got " + actualStone);
            }
        }
        if (wet) {
            int waterY = data.seaLevel() + data.waterAt(x, z);
            verifyWaterColumn(world, x, z, groundY, waterY, "grid");
        }
        // Paper stores noise biomes per 4x4x4 quart and queries the provider
        // at QuartPos.toBlock coordinates (the lower block coordinate of the quart).
        int biomeX = Math.floorDiv(x, 4) * 4;
        int biomeZ = Math.floorDiv(z, 4) * 4;
        Biome expectedBiome = TherianBiomeProvider.biomeForCode(data.biomeAt(biomeX, biomeZ));
        if (world.getBiome(x, groundY, z) != expectedBiome) {
            throw new IllegalStateException("biome mismatch at " + x + "," + groundY + "," + z);
        }
    }

    private record GridResult(int points, int chunks, long elapsedNanos, long totalChunkNanos, long maxChunkNanos) {}
}
