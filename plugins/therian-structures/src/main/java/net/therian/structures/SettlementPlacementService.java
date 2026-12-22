package net.therian.structures;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.sk89q.worldedit.EditSession;
import com.sk89q.worldedit.WorldEdit;
import com.sk89q.worldedit.WorldEditException;
import com.sk89q.worldedit.bukkit.BukkitAdapter;
import com.sk89q.worldedit.extent.clipboard.Clipboard;
import com.sk89q.worldedit.extent.clipboard.io.ClipboardFormat;
import com.sk89q.worldedit.extent.clipboard.io.ClipboardFormats;
import com.sk89q.worldedit.extent.clipboard.io.ClipboardReader;
import com.sk89q.worldedit.function.operation.Operation;
import com.sk89q.worldedit.function.operation.Operations;
import com.sk89q.worldedit.math.BlockVector3;
import com.sk89q.worldedit.math.transform.AffineTransform;
import com.sk89q.worldedit.session.ClipboardHolder;
import org.bukkit.ChatColor;
import org.bukkit.Location;
import org.bukkit.World;
import org.bukkit.entity.Player;
import org.bukkit.scheduler.BukkitRunnable;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;

final class SettlementPlacementService {
    private static final Pattern SAFE_ID = Pattern.compile("[a-z0-9_]{3,80}");
    private static final int MAX_PLACEMENTS = 12;
    private static final long MAX_SCHEMATIC_BYTES = 16L * 1024L * 1024L;
    private static final long MAX_PLAN_BLOCKS = 80_000L;
    private static final long MAX_SINGLE_VOLUME = 20_000L;

    private final TherianStructuresPlugin plugin;

    SettlementPlacementService(TherianStructuresPlugin plugin) {
        this.plugin = plugin;
    }

    void start(Player player, String planId) {
        if (!plugin.getServer().getPluginManager().isPluginEnabled("WorldEdit")) {
            player.sendMessage(ChatColor.RED + "Для размещения поселения требуется WorldEdit Bukkit 7.3.19.");
            return;
        }
        if (!SAFE_ID.matcher(planId).matches()) {
            player.sendMessage(ChatColor.RED + "Недопустимый ID плана.");
            return;
        }
        File planFile;
        try {
            File directory = plugin.getPlansDirectory().getCanonicalFile();
            planFile = new File(directory, planId + ".json").getCanonicalFile();
            if (!planFile.getParentFile().equals(directory) || !planFile.isFile()) {
                player.sendMessage(ChatColor.RED + "План поселения не найден: " + planId);
                return;
            }
        } catch (IOException exception) {
            player.sendMessage(ChatColor.RED + "Не удалось проверить путь плана.");
            plugin.getLogger().warning("Could not resolve settlement plan path: " + exception.getMessage());
            return;
        }

        final List<Placement> placements;
        try {
            placements = readPlan(planFile, player.getWorld());
        } catch (IOException | IllegalArgumentException exception) {
            player.sendMessage(ChatColor.RED + "План отклонён: " + exception.getMessage());
            return;
        }
        if (placements.isEmpty()) {
            player.sendMessage(ChatColor.YELLOW + "В плане нет построек для размещения.");
            return;
        }
        new PlacementJob(player, player.getWorld(), placements).runTaskTimer(plugin, 1L, 1L);
        player.sendMessage(ChatColor.YELLOW + "Проверка схем и подготовка поселения: "
                + placements.size() + " построек. Не запускайте параллельное размещение.");
    }

    private List<Placement> readPlan(File file, World world) throws IOException {
        JsonObject root;
        try (FileInputStream input = new FileInputStream(file);
             java.io.InputStreamReader reader = new java.io.InputStreamReader(input, java.nio.charset.StandardCharsets.UTF_8)) {
            JsonElement parsed = JsonParser.parseReader(reader);
            if (!parsed.isJsonObject()) {
                throw new IllegalArgumentException("корень JSON должен быть объектом");
            }
            root = parsed.getAsJsonObject();
        } catch (RuntimeException exception) {
            throw new IllegalArgumentException("некорректный JSON: " + exception.getMessage(), exception);
        }

        if (requiredInt(root, "schema_version") != 1) {
            throw new IllegalArgumentException("поддерживается только schema_version 1");
        }
        String siteId = requiredString(root, "site_id");
        if (siteId.isBlank()) {
            throw new IllegalArgumentException("site_id не должен быть пустым");
        }
        JsonArray array = requiredArray(root, "placements");
        if (array.size() < 1 || array.size() > MAX_PLACEMENTS) {
            throw new IllegalArgumentException("число построек должно быть от 1 до " + MAX_PLACEMENTS);
        }

        List<Placement> result = new ArrayList<>();
        Set<String> placementIds = new HashSet<>();
        List<Bounds> occupied = new ArrayList<>();
        long totalVolume = 0;
        for (int index = 0; index < array.size(); index++) {
            JsonElement element = array.get(index);
            if (!element.isJsonObject()) {
                throw new IllegalArgumentException("placements[" + index + "] должен быть объектом");
            }
            JsonObject item = element.getAsJsonObject();
            String id = requiredString(item, "building_id").toLowerCase(Locale.ROOT);
            if (!SAFE_ID.matcher(id).matches()) {
                throw new IllegalArgumentException("недопустимый building_id: " + id);
            }
            String placementId = optionalString(item, "id", id + "_" + index);
            if (!placementIds.add(placementId)) {
                throw new IllegalArgumentException("повторяется ID размещения: " + placementId);
            }
            int x = requiredInt(item, "x");
            int y = requiredInt(item, "y");
            int z = requiredInt(item, "z");
            int width = requiredInt(item, "width");
            int length = requiredInt(item, "length");
            int rotation = optionalInt(item, "rotation", 0);
            if (width < 1 || width > 64 || length < 1 || length > 64) {
                throw new IllegalArgumentException("недопустимый footprint у " + placementId);
            }
            if (rotation != 0 && rotation != 90 && rotation != 180 && rotation != 270) {
                throw new IllegalArgumentException("rotation должен быть 0, 90, 180 или 270: " + placementId);
            }
            int rotatedWidth = rotation % 180 == 0 ? width : length;
            int rotatedLength = rotation % 180 == 0 ? length : width;
            Bounds bounds = Bounds.centered(x, z, rotatedWidth, rotatedLength);
            if (occupied.stream().anyMatch(bounds::intersects)) {
                throw new IllegalArgumentException("пересекающиеся footprint-ы: " + placementId);
            }
            occupied.add(bounds);
            if (y < world.getMinHeight() || y >= world.getMaxHeight()) {
                throw new IllegalArgumentException("Y основания вне диапазона мира: " + placementId);
            }
            if (!insideWorldBorder(world, bounds)) {
                throw new IllegalArgumentException("постройка выходит за WorldBorder: " + placementId);
            }
            File schematic = resolveSchematic(id);
            if (schematic.length() <= 0 || schematic.length() > MAX_SCHEMATIC_BYTES) {
                throw new IllegalArgumentException("размер схемы вне лимита 1..16 MiB: " + id);
            }
            result.add(new Placement(placementId, id, schematic, x, y, z, width, length, rotation));
        }
        return result;
    }

    private File resolveSchematic(String id) throws IOException {
        File directory = plugin.getSchematicsDirectory().getCanonicalFile();
        File file = new File(directory, id + ".schem").getCanonicalFile();
        if (!file.getParentFile().equals(directory) || !file.isFile()) {
            throw new IllegalArgumentException("не найдена схема " + id);
        }
        return file;
    }

    private static boolean insideWorldBorder(World world, Bounds bounds) {
        Location center = world.getWorldBorder().getCenter();
        double half = world.getWorldBorder().getSize() / 2.0;
        return bounds.minX >= center.getX() - half && bounds.maxX < center.getX() + half
                && bounds.minZ >= center.getZ() - half && bounds.maxZ < center.getZ() + half;
    }

    private static JsonArray requiredArray(JsonObject object, String key) {
        JsonElement value = object.get(key);
        if (value == null || !value.isJsonArray()) {
            throw new IllegalArgumentException("поле " + key + " должно быть массивом");
        }
        return value.getAsJsonArray();
    }

    private static String requiredString(JsonObject object, String key) {
        JsonElement value = object.get(key);
        if (value == null || !value.isJsonPrimitive() || !value.getAsJsonPrimitive().isString()) {
            throw new IllegalArgumentException("поле " + key + " должно быть строкой");
        }
        return value.getAsString();
    }

    private static String optionalString(JsonObject object, String key, String fallback) {
        JsonElement value = object.get(key);
        return value == null ? fallback : value.getAsString();
    }

    private static int requiredInt(JsonObject object, String key) {
        JsonElement value = object.get(key);
        if (value == null || !value.isJsonPrimitive() || !value.getAsJsonPrimitive().isNumber()) {
            throw new IllegalArgumentException("поле " + key + " должно быть целым числом");
        }
        try {
            return value.getAsBigDecimal().intValueExact();
        } catch (ArithmeticException exception) {
            throw new IllegalArgumentException("поле " + key + " должно быть целым числом");
        }
    }

    private static int optionalInt(JsonObject object, String key, int fallback) {
        return object.has(key) ? requiredInt(object, key) : fallback;
    }

    private final class PlacementJob extends BukkitRunnable {
        private final Player player;
        private final World world;
        private final List<Placement> placements;
        private int index;
        private long placedBlocks;

        private PlacementJob(Player player, World world, List<Placement> placements) {
            this.player = player;
            this.world = world;
            this.placements = placements;
        }

        @Override
        public void run() {
            if (!plugin.isEnabled() || !player.isOnline() || player.getWorld() != world) {
                cancel();
                return;
            }
            if (index >= placements.size()) {
                cancel();
                player.sendMessage(ChatColor.GREEN + "Размещение завершено: " + placements.size()
                        + " построек, " + placedBlocks + " блоков по объёму схем.");
                return;
            }
            Placement placement = placements.get(index);
            try {
                Clipboard clipboard = loadClipboard(placement.schematic);
                long volume = clipboard.getRegion().getVolume();
                if (volume <= 0 || volume > MAX_SINGLE_VOLUME
                        || placedBlocks + volume > MAX_PLAN_BLOCKS) {
                    throw new IllegalArgumentException("превышен лимит объёма схемы/плана");
                }
                int actualWidth = clipboard.getRegion().getWidth();
                int actualLength = clipboard.getRegion().getLength();
                if (actualWidth != placement.width || actualLength != placement.length) {
                    throw new IllegalArgumentException("размер схемы не совпадает с footprint: "
                            + placement.buildingId + " (" + actualWidth + "x" + actualLength
                            + ", ожидалось " + placement.width + "x" + placement.length + ")");
                }
                clipboard.setOrigin(BlockVector3.at(placement.width / 2, 0, placement.length / 2));
                ClipboardHolder holder = new ClipboardHolder(clipboard);
                if (placement.rotation != 0) {
                    holder.setTransform(holder.getTransform().combine(
                            new AffineTransform().rotateY(-placement.rotation)));
                }
                try (EditSession session = WorldEdit.getInstance()
                        .newEditSession(BukkitAdapter.adapt(world))) {
                    Operation operation = holder.createPaste(session)
                            .to(BlockVector3.at(placement.x, placement.y, placement.z))
                            .ignoreAirBlocks(false)
                            .build();
                    Operations.complete(operation);
                }
                placedBlocks += volume;
                index++;
                player.sendMessage(ChatColor.GRAY + "Размещено " + index + "/" + placements.size()
                        + ": " + placement.buildingId);
            } catch (IOException | WorldEditException | RuntimeException exception) {
                cancel();
                plugin.getLogger().severe("Settlement placement stopped at " + placement.placementId
                        + ": " + exception.getMessage());
                player.sendMessage(ChatColor.RED + "Размещение остановлено на "
                        + placement.placementId + ". Уже размещённые здания не откатываются; проверьте мир.");
            }
        }
    }

    private static Clipboard loadClipboard(File file) throws IOException, WorldEditException {
        ClipboardFormat format = ClipboardFormats.findByFile(file);
        if (format == null) {
            throw new IOException("WorldEdit не распознал " + file.getName());
        }
        try (FileInputStream input = new FileInputStream(file);
             ClipboardReader reader = format.getReader(input)) {
            return reader.read();
        }
    }

    private record Placement(String placementId, String buildingId, File schematic,
                             int x, int y, int z, int width, int length, int rotation) { }

    private record Bounds(int minX, int maxX, int minZ, int maxZ) {
        static Bounds centered(int x, int z, int width, int length) {
            int halfX = (width - 1) / 2;
            int halfZ = (length - 1) / 2;
            return new Bounds(x - halfX, x + (width - 1 - halfX),
                    z - halfZ, z + (length - 1 - halfZ));
        }

        boolean intersects(Bounds other) {
            return minX <= other.maxX && maxX >= other.minX
                    && minZ <= other.maxZ && maxZ >= other.minZ;
        }
    }
}
