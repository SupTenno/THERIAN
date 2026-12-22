package net.therian.worldgen;

import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.generator.ChunkGenerator;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.plugin.java.JavaPlugin;

import java.io.IOException;
import java.io.InputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.nio.file.Files;
import java.nio.file.Path;

public final class TherianWorldGenPlugin extends JavaPlugin {
    private WorldGenData data;
    private TherianChunkGenerator generator;
    private String bundleSha256;

    @Override
    public void onEnable() {
        Path bundle = getDataFolder().toPath().resolve("terrain.bundle");
        if (!Files.isRegularFile(bundle)) {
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
                + ", terrain.bundle sha256=" + bundleSha256);
    }

    private void loadBundle(Path path) throws IOException {
        String beforeLoadSha256 = sha256(path);
        WorldGenData loaded = WorldGenData.load(path);
        String afterLoadSha256 = sha256(path);
        if (!beforeLoadSha256.equals(afterLoadSha256)) {
            throw new IOException("terrain.bundle changed while Paper was loading it");
        }
        data = loaded;
        bundleSha256 = afterLoadSha256;
        generator = new TherianChunkGenerator(data);
    }

    private static String sha256(Path path) throws IOException {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            try (InputStream input = Files.newInputStream(path)) {
                byte[] buffer = new byte[64 * 1024];
                int read;
                while ((read = input.read(buffer)) != -1) {
                    digest.update(buffer, 0, read);
                }
            }
            return HexFormat.of().formatHex(digest.digest());
        } catch (NoSuchAlgorithmException exception) {
            throw new IOException("SHA-256 is unavailable", exception);
        }
    }

    @Override
    public ChunkGenerator getDefaultWorldGenerator(String worldName, String id) {
        if (generator == null) {
            Path bundle = getDataFolder().toPath().resolve("terrain.bundle");
            try {
                loadBundle(bundle);
            } catch (IOException exception) {
                throw new IllegalStateException("Cannot initialize THERIAN world generator", exception);
            }
        }
        if (id != null && !id.isBlank() && !id.equalsIgnoreCase("continent-01")) {
            getLogger().warning("Unknown generator id '" + id + "' for world '" + worldName + "'.");
            return null;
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
        Material air = world.getBlockAt(x, y + 1, z).getType();
        if (ground.isAir() || ground == Material.WATER || !air.isAir()) {
            throw new IllegalStateException("spawn column is not safe at " + x + "," + z);
        }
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
