package net.therian.worldgen;

import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.generator.ChunkGenerator;
import org.bukkit.plugin.java.JavaPlugin;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;

public final class TherianWorldGenPlugin extends JavaPlugin {
    private WorldGenData data;
    private TherianChunkGenerator generator;
    private byte[] bundleDigest;

    @Override
    public void onEnable() {
        Path bundle = getDataFolder().toPath().resolve("terrain.bundle");
        if (!Files.exists(bundle, LinkOption.NOFOLLOW_LINKS)) {
            getLogger().warning("terrain.bundle отсутствует. Генератор будет недоступен до установки файла.");
            return;
        }
        try {
            loadBundle(bundle);
        } catch (IOException exception) {
            getLogger().severe("Не удалось проверить terrain.bundle: " + exception.getMessage());
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        getLogger().info("THERIAN WorldGen загружен: " + data.width() + "x" + data.height()
                + ", spawn=" + data.worldSpawnX() + "," + data.worldSpawnZ());
    }

    private void loadBundle(Path path) throws IOException {
        byte[] expectedDigest = TerrainBundleIntegrity.readExpectedDigest(path);
        WorldGenData loadedData = WorldGenData.load(path, expectedDigest);
        Path worldContainer = getServer().getWorldContainer().toPath();

        this.bundleDigest = expectedDigest.clone();
        this.data = loadedData;
        this.generator = new TherianChunkGenerator(loadedData, worldContainer, this.bundleDigest);
    }

    static boolean supportsGeneratorId(String id) {
        return id == null || id.isBlank() || id.equalsIgnoreCase("continent-01");
    }

    @Override
    public ChunkGenerator getDefaultWorldGenerator(String worldName, String id) {
        // Reject unknown IDs before touching the bundle or creating any world state.
        if (!supportsGeneratorId(id)) {
            getLogger().warning("Unknown generator id '" + id + "' for world '" + worldName + "'.");
            return null;
        }

        try {
            TerrainBundlePin.resolveWorldFolder(getServer().getWorldContainer().toPath(), worldName);
            if (generator == null) {
                loadBundle(getDataFolder().toPath().resolve("terrain.bundle"));
            }
        } catch (IOException exception) {
            throw new IllegalStateException("Cannot initialize THERIAN world generator for '"
                    + worldName + "'", exception);
        }
        return generator;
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
        try {
            generator.pinWorld(world.getName());
            verifySpawn(world);
            verifyWaterSample(world, data.oceanSample(), "океан");
            verifyWaterSample(world, data.riverSample(), "река");
            verifyWaterSample(world, data.lakeSample(), "озеро");
            sender.sendMessage("THERIAN WorldGen: проверка поверхности, спавна и водных слоёв пройдена.");
            getLogger().info("Worldgen verification passed for Paper world 'therian'.");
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
        Material feet = world.getBlockAt(x, y + 1, z).getType();
        Material head = world.getBlockAt(x, y + 2, z).getType();
        if (ground.isAir() || ground == Material.WATER || !hasSpawnClearance(feet, head)) {
            throw new IllegalStateException("spawn column is not safe at " + x + "," + z);
        }
    }

    static boolean hasSpawnClearance(Material feet, Material head) {
        return feet.isAir() && head.isAir();
    }

    private void verifyWaterSample(World world, int sample, String label) {
        if (sample < 0) return;
        int x = data.sampleX(sample);
        int z = data.sampleZ(sample);
        int y = data.seaLevel() + data.waterAt(x, z);
        world.getChunkAt(x >> 4, z >> 4);
        if (world.getBlockAt(x, y, z).getType() != Material.WATER) {
            throw new IllegalStateException(label + " water block missing at " + x + "," + y + "," + z);
        }
    }
}
