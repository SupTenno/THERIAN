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
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Pattern;

final class SettlementPlacementService {
    private static final Pattern SAFE_ID = Pattern.compile("[a-z0-9_]{3,80}");
    private static final int MAX_PLACEMENTS = 12;
    private static final long MAX_PLAN_FILE_BYTES = 1L * 1024L * 1024L;
    private static final long MAX_SCHEMATIC_BYTES = 16L * 1024L * 1024L;
    private static final long MAX_PLAN_BLOCKS = 80_000L;
    private static final long MAX_SINGLE_VOLUME = 20_000L;

    private final TherianStructuresPlugin plugin;
    private final SettlementPlacementLedger ledger;
    private final Set<UUID> activePlayers = new HashSet<>();

    SettlementPlacementService(TherianStructuresPlugin plugin) throws IOException {
        this.plugin = plugin;
        this.ledger = new SettlementPlacementLedger(
                plugin.getDataFolder().toPath().resolve("placement-ledger"));
    }

    void start(Player player, String planId) {
        if (!plugin.getServer().getPluginManager().isPluginEnabled("WorldEdit")) {
            player.sendMessage(ChatColor.RED + "Для размещения поселения требуется WorldEdit Bukkit 7.3.19.");
            return;
        }
        if (!activePlayers.isEmpty() || !activePlayers.add(player.getUniqueId())) {
            player.sendMessage(ChatColor.RED + "На сервере уже выполняется размещение поселения.");
            return;
        }
        if (!SAFE_ID.matcher(planId).matches()) {
            activePlayers.remove(player.getUniqueId());
            player.sendMessage(ChatColor.RED + "Недопустимый ID плана.");
            return;
        }
        File planFile;
        try {
            File directory = plugin.getPlansDirectory().getCanonicalFile();
            File candidate = new File(directory, planId + ".json");
            if (Files.isSymbolicLink(candidate.toPath())) {
                throw new IOException("символические ссылки на JSON-планы запрещены");
            }
            File canonicalCandidate = candidate.getCanonicalFile();
            if (!canonicalCandidate.getParentFile().equals(directory) || !canonicalCandidate.isFile()) {
                activePlayers.remove(player.getUniqueId());
                player.sendMessage(ChatColor.RED + "План поселения не найден: " + planId);
                return;
            }
            // Keep the original in-directory path so PlacementPlanFiles can open it
            // with NOFOLLOW_LINKS; do not erase a symlink by canonicalizing it away.
            planFile = candidate;
            if (planFile.length() <= 0 || planFile.length() > MAX_PLAN_FILE_BYTES) {
                activePlayers.remove(player.getUniqueId());
                player.sendMessage(ChatColor.RED + "Размер JSON-плана должен быть от 1 байта до 1 MiB.");
                return;
            }
        } catch (IOException exception) {
            activePlayers.remove(player.getUniqueId());
            player.sendMessage(ChatColor.RED + "Не удалось проверить путь плана.");
            plugin.getLogger().warning("Could not resolve settlement plan path: " + exception.getMessage());
            return;
        }

        final PreparedPlan preparedPlan;
        try {
            preparedPlan = readPlan(planFile, player.getWorld());
        } catch (IOException | RuntimeException exception) {
            activePlayers.remove(player.getUniqueId());
            player.sendMessage(ChatColor.RED + "План отклонён: " + exception.getMessage());
            return;
        }
        List<Placement> placements = preparedPlan.placements();
        if (placements.isEmpty()) {
            activePlayers.remove(player.getUniqueId());
            player.sendMessage(ChatColor.YELLOW + "В плане нет построек для размещения.");
            return;
        }
        try {
            SettlementPlacementLedger.Entry previous = ledger.find(
                    player.getWorld().getUID(), preparedPlan.siteId());
            if (previous != null) {
                throw new SettlementPlacementLedger.AlreadyClaimedException(previous);
            }
        } catch (IOException | RuntimeException exception) {
            activePlayers.remove(player.getUniqueId());
            player.sendMessage(ChatColor.RED + "Повторный запуск запрещён: " + exception.getMessage());
            plugin.getLogger().warning("Settlement placement ledger rejected "
                    + preparedPlan.siteId() + ": " + exception.getMessage());
            return;
        }
        try {
            new PlacementJob(player, player.getWorld(), preparedPlan).runTaskTimer(plugin, 1L, 1L);
        } catch (RuntimeException exception) {
            activePlayers.remove(player.getUniqueId());
            player.sendMessage(ChatColor.RED + "Не удалось запустить задачу размещения.");
            plugin.getLogger().warning("Could not schedule settlement placement: " + exception.getMessage());
            return;
        }
        player.sendMessage(ChatColor.YELLOW + "Проверка схем и подготовка поселения: "
                + placements.size() + " построек. Первый запуск будет зафиксирован в журнале перед вставкой.");
    }

    private PreparedPlan readPlan(File file, World world) throws IOException {
        byte[] planBytes = PlacementPlanFiles.read(file.toPath(), MAX_PLAN_FILE_BYTES);
        JsonObject root;
        try {
            JsonElement parsed = JsonParser.parseString(new String(planBytes, StandardCharsets.UTF_8));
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
        if (!SAFE_ID.matcher(siteId).matches()) {
            throw new IllegalArgumentException("site_id должен содержать 3..80 символов a-z, 0-9 или _");
        }
        JsonObject qa = root.has("qa") && root.get("qa").isJsonObject()
                ? root.getAsJsonObject("qa") : null;
        if (qa == null
                || !requiredTrue(qa, "all_footprints_inside_terrain")
                || !requiredTrue(qa, "all_footprints_inside_site_radius")
                || !requiredTrue(qa, "all_placements_non_overlapping")
                || !requiredTrue(qa, "roads_avoid_building_footprints")
                || !requiredTrue(qa, "all_roads_inside_site_radius")) {
            throw new IllegalArgumentException("QA плана не подтверждает границы, пересечения и дорожные коридоры");
        }
        JsonArray array = requiredArray(root, "placements");
        if (array.size() < 1 || array.size() > MAX_PLACEMENTS) {
            throw new IllegalArgumentException("число построек должно быть от 1 до " + MAX_PLACEMENTS);
        }

        List<Placement> result = new ArrayList<>();
        Set<String> placementIds = new HashSet<>();
        List<PlacementGeometry.Bounds> occupied = new ArrayList<>();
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
            if (!SAFE_ID.matcher(placementId).matches()) {
                throw new IllegalArgumentException("недопустимый ID размещения: " + placementId);
            }
            if (!placementIds.add(placementId)) {
                throw new IllegalArgumentException("повторяется ID размещения: " + placementId);
            }
            int x = requiredInt(item, "x");
            int y = requiredInt(item, "y");
            int z = requiredInt(item, "z");
            int width = requiredInt(item, "width");
            int length = requiredInt(item, "length");
            int rotation = optionalInt(item, "rotation", 0);
            JsonObject terrain = item.has("terrain") && item.get("terrain").isJsonObject()
                    ? item.getAsJsonObject("terrain") : null;
            if (terrain == null || requiredInt(terrain, "min_height") != requiredInt(terrain, "max_height")) {
                throw new IllegalArgumentException("для безопасной посадки пока принимаются только ровные footprint-ы: "
                        + placementId);
            }
            if (width < 1 || width > 64 || length < 1 || length > 64
                    || width % 2 == 0 || length % 2 == 0) {
                throw new IllegalArgumentException("footprint должен иметь нечётные размеры от 1 до 63: "
                        + placementId);
            }
            if (rotation != 0 && rotation != 90 && rotation != 180 && rotation != 270) {
                throw new IllegalArgumentException("rotation должен быть 0, 90, 180 или 270: " + placementId);
            }
            int rotatedWidth = PlacementGeometry.rotatedWidth(width, length, rotation);
            int rotatedLength = PlacementGeometry.rotatedLength(width, length, rotation);
            PlacementGeometry.Bounds bounds = PlacementGeometry.centered(x, z, rotatedWidth, rotatedLength);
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
        return new PreparedPlan(siteId, sha256(planBytes), result);
    }

    private static String sha256(byte[] bytes) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 недоступен в этой Java runtime.", exception);
        }
    }

    private File resolveSchematic(String id) throws IOException {
        File directory = plugin.getSchematicsDirectory().getCanonicalFile();
        File file = new File(directory, id + ".schem").getCanonicalFile();
        if (!file.getParentFile().equals(directory) || !file.isFile()) {
            throw new IllegalArgumentException("не найдена схема " + id);
        }
        return file;
    }

    private static boolean insideWorldBorder(World world, PlacementGeometry.Bounds bounds) {
        Location center = world.getWorldBorder().getCenter();
        return PlacementGeometry.insideWorldBorder(
                bounds, center.getX(), center.getZ(), world.getWorldBorder().getSize());
    }

    private static boolean requiredTrue(JsonObject object, String key) {
        JsonElement value = object.get(key);
        return value != null && value.isJsonPrimitive()
                && value.getAsJsonPrimitive().isBoolean() && value.getAsBoolean();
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
        if (value == null) {
            return fallback;
        }
        if (!value.isJsonPrimitive() || !value.getAsJsonPrimitive().isString()) {
            throw new IllegalArgumentException("поле " + key + " должно быть строкой");
        }
        return value.getAsString();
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
        private final PreparedPlan preparedPlan;
        private final List<Placement> placements;
        private final List<Clipboard> clipboards = new ArrayList<>();
        private int preflightIndex;
        private int placementIndex;
        private long preflightVolume;
        private long placedBlocks;
        private boolean ledgerClaimed;

        private PlacementJob(Player player, World world, PreparedPlan preparedPlan) {
            this.player = player;
            this.world = world;
            this.preparedPlan = preparedPlan;
            this.placements = preparedPlan.placements();
        }

        @Override
        public void run() {
            if (!plugin.isEnabled() || !player.isOnline() || player.getWorld() != world) {
                activePlayers.remove(player.getUniqueId());
                cancel();
                return;
            }
            if (preflightIndex < placements.size()) {
                preflightNext();
                return;
            }
            if (placementIndex >= placements.size()) {
                activePlayers.remove(player.getUniqueId());
                cancel();
                player.sendMessage(ChatColor.GREEN + "Размещение завершено: " + placements.size()
                        + " построек, " + placedBlocks + " блоков по объёму схем.");
                return;
            }
            placeNext();
        }

        private void preflightNext() {
            Placement placement = placements.get(preflightIndex);
            try {
                Clipboard clipboard = loadClipboard(placement.schematic());
                BlockVector3 regionMin = clipboard.getRegion().getMinimumPoint();
                if (regionMin.getBlockX() != 0 || regionMin.getBlockY() != 0
                        || regionMin.getBlockZ() != 0) {
                    throw new IllegalArgumentException("схема должна иметь region minimum (0, 0, 0): "
                            + placement.buildingId());
                }
                int expectedWidth = placement.width();
                int expectedLength = placement.length();
                if (clipboard.getRegion().getWidth() != expectedWidth
                        || clipboard.getRegion().getLength() != expectedLength) {
                    throw new IllegalArgumentException("размер схемы не совпадает с footprint: "
                            + placement.buildingId());
                }
                long volume = clipboard.getRegion().getVolume();
                if (volume <= 0 || volume > MAX_SINGLE_VOLUME
                        || preflightVolume + volume > MAX_PLAN_BLOCKS) {
                    throw new IllegalArgumentException("превышен лимит объёма схем: "
                            + placement.buildingId());
                }
                if ((long) placement.y() + clipboard.getRegion().getHeight() > world.getMaxHeight()) {
                    throw new IllegalArgumentException("схема выходит за верхнюю границу мира: "
                            + placement.buildingId());
                }
                preflightVolume += volume;
                clipboards.add(clipboard);
                preflightIndex++;
            } catch (IOException | WorldEditException | RuntimeException exception) {
                activePlayers.remove(player.getUniqueId());
                cancel();
                player.sendMessage(ChatColor.RED + "Предварительная проверка остановлена: "
                        + exception.getMessage());
                plugin.getLogger().warning("Settlement preflight failed for "
                        + placement.buildingId() + ": " + exception.getMessage());
            }
        }

        private void placeNext() {
            Placement placement = placements.get(placementIndex);
            Clipboard clipboard = clipboards.get(placementIndex);
            int rotatedWidth = PlacementGeometry.rotatedWidth(
                    placement.width(), placement.length(), placement.rotation());
            int rotatedLength = PlacementGeometry.rotatedLength(
                    placement.width(), placement.length(), placement.rotation());
            PlacementGeometry.Bounds bounds = PlacementGeometry.centered(
                    placement.x(), placement.z(), rotatedWidth, rotatedLength);
            if (!insideWorldBorder(world, bounds)) {
                activePlayers.remove(player.getUniqueId());
                cancel();
                player.sendMessage(ChatColor.RED + "Размещение остановлено: WorldBorder изменился, "
                        + "постройка выходит за новые границы: " + placement.buildingId());
                plugin.getLogger().warning("Settlement placement stopped because WorldBorder changed before "
                        + placement.buildingId());
                return;
            }
            if (placement.y() < world.getMinHeight()
                    || (long) placement.y() + clipboard.getRegion().getHeight() > world.getMaxHeight()) {
                activePlayers.remove(player.getUniqueId());
                cancel();
                player.sendMessage(ChatColor.RED + "Размещение остановлено: высотные границы мира изменились "
                        + "или схема больше не помещается: " + placement.buildingId());
                plugin.getLogger().warning("Settlement placement stopped because world height bounds changed before "
                        + placement.buildingId());
                return;
            }
            try (EditSession editSession = WorldEdit.getInstance()
                    .newEditSession(BukkitAdapter.adapt(world))) {
                // Planner coordinates identify the center of the footprint. Sponge
                // schematics are generated with a zero origin, so move the clipboard
                // origin to the footprint center before applying a rotation.
                clipboard.setOrigin(BlockVector3.at(
                        placement.width() / 2, 0, placement.length() / 2));
                ClipboardHolder holder = new ClipboardHolder(clipboard);
                if (placement.rotation() != 0) {
                    holder.setTransform(new AffineTransform().rotateY(placement.rotation()));
                }
                Operation operation = holder.createPaste(editSession)
                        .to(BlockVector3.at(placement.x(), placement.y(), placement.z()))
                        .ignoreAirBlocks(false)
                        .copyEntities(false)
                        .build();
                if (!ledgerClaimed) {
                    ledger.begin(world.getUID(), preparedPlan.siteId(), preparedPlan.sha256());
                    ledgerClaimed = true;
                }
                Operations.complete(operation);
                placedBlocks += clipboard.getRegion().getVolume();
                placementIndex++;
                player.sendMessage(ChatColor.GRAY + "Размещено "
                        + placementIndex + "/" + placements.size() + ": " + placement.buildingId());
            } catch (WorldEditException | IOException | RuntimeException exception) {
                activePlayers.remove(player.getUniqueId());
                cancel();
                player.sendMessage(ChatColor.RED + "Размещение остановлено на "
                        + placement.buildingId() + ": " + exception.getMessage()
                        + (ledgerClaimed ? ". Повторный запуск заблокирован журналом до ручной проверки мира." : ""));
                plugin.getLogger().warning("Settlement placement failed for "
                        + placement.buildingId() + ": " + exception.getMessage());
                return;
            }
            if (placementIndex == placements.size()) {
                try {
                    ledger.complete(world.getUID(), preparedPlan.siteId(), preparedPlan.sha256());
                } catch (IOException | RuntimeException exception) {
                    activePlayers.remove(player.getUniqueId());
                    cancel();
                    player.sendMessage(ChatColor.RED + "Все постройки вставлены, но журнал завершения не сохранён. "
                            + "Не запускайте план повторно; проверьте журнал сервера.");
                    plugin.getLogger().severe("Settlement paste completed but ledger finalization failed for "
                            + preparedPlan.siteId() + ": " + exception.getMessage());
                }
            }
        }
    }

    private static Clipboard loadClipboard(File file) throws IOException, WorldEditException {
        ClipboardFormat format = ClipboardFormats.findByFile(file);
        if (format == null) {
            throw new IOException("WorldEdit не распознал " + file.getName());
        }
        byte[] schematicBytes = PlacementPlanFiles.read(file.toPath(), MAX_SCHEMATIC_BYTES);
        try (ClipboardReader reader = format.getReader(new ByteArrayInputStream(schematicBytes))) {
            return reader.read();
        }
    }

    private record PreparedPlan(String siteId, String sha256, List<Placement> placements) { }

    private record Placement(String placementId, String buildingId, File schematic,
                             int x, int y, int z, int width, int length, int rotation) { }


}
