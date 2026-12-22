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
import com.sk89q.worldedit.extent.clipboard.io.ClipboardReader;
import com.sk89q.worldedit.function.operation.Operation;
import com.sk89q.worldedit.function.operation.Operations;
import com.sk89q.worldedit.math.BlockVector3;
import com.sk89q.worldedit.session.ClipboardHolder;
import org.bukkit.ChatColor;
import org.bukkit.HeightMap;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.WorldBorder;
import org.bukkit.block.Block;
import org.bukkit.configuration.InvalidConfigurationException;
import org.bukkit.configuration.file.YamlConfiguration;
import org.bukkit.scheduler.BukkitRunnable;
import org.bukkit.scheduler.BukkitTask;

import java.io.File;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Pattern;

final class SettlementBuildService {
    private static final Pattern SAFE_ID = Pattern.compile("[a-z0-9_]{3,80}");
    private static final long MAX_VOLUME = 8_000L;
    private static final long MAX_FILE_BYTES = 32L * 1024L * 1024L;
    private static final long MAX_PLAN_BYTES = 2L * 1024L * 1024L;
    private static final long MAX_TOTAL_UNCOMPRESSED_SCHEMATIC_BYTES = 32L * 1024L * 1024L;
    private static final int MAX_ROAD_BLOCKS = 25_000;
    private static final int ROADS_PER_TICK = 128;

    private final TherianStructuresPlugin plugin;
    private BukkitTask activeTask;

    SettlementBuildService(TherianStructuresPlugin plugin) {
        this.plugin = plugin;
    }

    boolean start(World world, File planFile, org.bukkit.command.CommandSender sender) {
        if (activeTask != null) {
            sender.sendMessage(ChatColor.RED + "Уже выполняется размещение поселения.");
            return false;
        }
        try {
            byte[] bytes;
            try (var input = SchematicFiles.open(planFile, MAX_PLAN_BYTES)) {
                bytes = input.readAllBytes();
            }
            if (bytes.length <= 0 || bytes.length > MAX_PLAN_BYTES) {
                throw new IllegalArgumentException("Размер JSON-плана должен быть от 1 байта до 2 MiB.");
            }
            String hash = sha256(bytes);
            SettlementPlan plan = parsePlan(new String(bytes, StandardCharsets.UTF_8));
            Progress progress = loadProgress(hash, world.getUID());
            SettlementProgressRecord.validateForPlan(
                    progress.nextBuilding, progress.nextRoad, progress.complete, progress.buildingInProgress,
                    plan.buildings.size(), plan.roads.size()
            );
            if (progress.complete) {
                sender.sendMessage(ChatColor.YELLOW + "Этот план уже размещён в данном мире.");
                return false;
            }

            // Completed buildings may have changed the surface. If the checkpoint
            // marks a building in progress, re-paste and verify it; otherwise
            // validate the next untouched building against the actual world.
            int firstTerrainCheckIndex = progress.started && progress.buildingInProgress
                    ? progress.nextBuilding + 1 : progress.nextBuilding;
            List<PreparedBuilding> buildings = prepareBuildings(world, plan, firstTerrainCheckIndex);
            validateRoads(world, plan);

            // Preserve an interrupted paste marker until the same building is
            // marked in-progress again inside the scheduled task. Clearing it
            // here would make a crash between preflight and paste unrecoverable.
            saveProgress(hash, world.getUID(), progress.nextBuilding, progress.nextRoad,
                    false, progress.buildingInProgress);
            sender.sendMessage(ChatColor.GREEN + "План проверен: " + buildings.size()
                    + " зданий, " + plan.roads.size() + " дорожных блоков. Начинаю размещение.");
            plugin.getLogger().info("Starting settlement " + plan.siteId + " in world " + world.getName()
                    + " from " + planFile.getName() + " (resume building " + progress.nextBuilding
                    + ", road " + progress.nextRoad + ").");

            activeTask = new BukkitRunnable() {
                private int buildingIndex = progress.nextBuilding;
                private int roadIndex = progress.nextRoad;

                @Override
                public void run() {
                    try {
                        if (buildingIndex < buildings.size()) {
                            PreparedBuilding building = buildings.get(buildingIndex);
                            saveProgress(hash, world.getUID(), buildingIndex, roadIndex, false, true);
                            pasteAndVerify(world, building);
                            buildingIndex++;
                            saveProgress(hash, world.getUID(), buildingIndex, roadIndex, false, false);
                            sender.sendMessage(ChatColor.GRAY + "Постройки: " + buildingIndex + "/" + buildings.size());
                            return;
                        }

                        int end = Math.min(roadIndex + ROADS_PER_TICK, plan.roads.size());
                        for (; roadIndex < end; roadIndex++) {
                            placeRoadBlock(world, plan.roads.get(roadIndex));
                        }
                        saveProgress(hash, world.getUID(), buildingIndex, roadIndex, false, false);
                        if (roadIndex < plan.roads.size()) return;

                        saveProgress(hash, world.getUID(), buildingIndex, roadIndex, true, false);
                        sender.sendMessage(ChatColor.GREEN + "Поселение размещено: " + buildings.size()
                                + " зданий, " + plan.roads.size() + " дорожных блоков.");
                        plugin.getLogger().info("Settlement build complete: site=" + plan.siteId
                                + ", world=" + world.getName() + ", buildings=" + buildings.size()
                                + ", verified_non_air_blocks=" + buildings.stream().mapToLong(b -> b.expectedNonAir).sum()
                                + ", road_blocks=" + plan.roads.size() + ".");
                        cancelActive();
                    } catch (Exception exception) {
                        plugin.getLogger().severe("Settlement build stopped; progress was preserved: " + exception.getMessage());
                        sender.sendMessage(ChatColor.RED + "Размещение остановлено. Прогресс сохранён; причина записана в журнал сервера.");
                        cancelActive();
                    }
                }
            }.runTaskTimer(plugin, 1L, 1L);
            return true;
        } catch (Exception exception) {
            plugin.getLogger().warning("Settlement plan rejected: " + exception.getMessage());
            sender.sendMessage(ChatColor.RED + "План не прошёл проверку: " + exception.getMessage());
            return false;
        }
    }

    private void cancelActive() {
        if (activeTask != null) {
            activeTask.cancel();
            activeTask = null;
        }
    }

    private List<PreparedBuilding> prepareBuildings(World world, SettlementPlan plan, int firstTerrainCheckIndex) throws IOException, WorldEditException {
        List<PreparedBuilding> prepared = new ArrayList<>();
        // This cache is deliberately scoped to one build request: repeated placements
        // reuse an immutable-in-practice clipboard without retaining files across builds.
        LinkedHashMap<String, LoadedSchematic> loadedSchematics = new LinkedHashMap<>();
        long totalUncompressedSchematicBytes = 0L;
        for (int index = 0; index < plan.buildings.size(); index++) {
            Building building = plan.buildings.get(index);
            if (!SAFE_ID.matcher(building.schematicId).matches()) {
                throw new IllegalArgumentException("Недопустимый ID постройки: " + building.schematicId);
            }
            File candidate = new File(plugin.getSchematicsDirectory(), building.schematicId + ".schem");
            File file = SchematicFiles.resolve(plugin.getSchematicsDirectory(), candidate);
            if (file.length() <= 0 || file.length() > MAX_FILE_BYTES) {
                throw new IllegalArgumentException("Недопустимый размер схемы " + file.getName());
            }

            LoadedSchematic loaded = loadedSchematics.get(building.schematicId);
            if (loaded == null) {
                SchematicFiles.ValidatedData schematicData = SchematicFiles.readValidated(
                        file, MAX_FILE_BYTES, SchematicFiles.MAX_UNCOMPRESSED_BYTES);
                long uncompressedBytes = schematicData.uncompressedBytes();
                if (uncompressedBytes > MAX_TOTAL_UNCOMPRESSED_SCHEMATIC_BYTES
                        - totalUncompressedSchematicBytes) {
                    throw new IllegalArgumentException("Суммарный объём распакованных схем превышает 32 MiB.");
                }
                totalUncompressedSchematicBytes += uncompressedBytes;

                ClipboardFormat format = SchematicFiles.findFormat(schematicData.compressedBytes());
                if (format == null) throw new IllegalArgumentException("WorldEdit не распознал " + file.getName());

                Clipboard clipboard;
                try (var input = new ByteArrayInputStream(schematicData.compressedBytes());
                     ClipboardReader reader = format.getReader(input)) {
                    clipboard = reader.read();
                }
                var loadedRegion = clipboard.getRegion();
                long volume = loadedRegion.getVolume();
                if (volume <= 0 || volume > MAX_VOLUME) {
                    throw new IllegalArgumentException("Схема " + file.getName() + " превышает лимит объёма.");
                }

                long nonAir = 0;
                for (BlockVector3 point : loadedRegion) {
                    if (!"minecraft:air".equals(clipboard.getBlock(point).getBlockType().getId())) nonAir++;
                }
                loaded = new LoadedSchematic(file.getName(), clipboard, nonAir);
                loadedSchematics.put(building.schematicId, loaded);
            }

            Clipboard clipboard = loaded.clipboard;
            var region = clipboard.getRegion();
            if (region.getWidth() != building.width || region.getLength() != building.length) {
                throw new IllegalArgumentException("Размеры " + loaded.fileName
                        + " не совпадают с footprint плана.");
            }

            BlockVector3 min = region.getMinimumPoint();
            BlockVector3 max = region.getMaximumPoint();
            BlockVector3 clipboardOrigin = clipboard.getOrigin();
            long targetMinX = (long) building.x - (building.width - 1L) / 2L;
            long targetMinY = building.y;
            long targetMinZ = (long) building.z - (building.length - 1L) / 2L;
            long targetOriginX = targetMinX - ((long) min.getX() - clipboardOrigin.getX());
            long targetOriginY = targetMinY - ((long) min.getY() - clipboardOrigin.getY());
            long targetOriginZ = targetMinZ - ((long) min.getZ() - clipboardOrigin.getZ());
            long targetMaxX = targetOriginX + ((long) max.getX() - clipboardOrigin.getX());
            long targetMaxY = targetOriginY + ((long) max.getY() - clipboardOrigin.getY());
            long targetMaxZ = targetOriginZ + ((long) max.getZ() - clipboardOrigin.getZ());
            if (!fitsInt(targetOriginX) || !fitsInt(targetOriginY) || !fitsInt(targetOriginZ)
                    || !fitsInt(targetMinX) || !fitsInt(targetMinY) || !fitsInt(targetMinZ)
                    || !fitsInt(targetMaxX) || !fitsInt(targetMaxY) || !fitsInt(targetMaxZ)) {
                throw new IllegalArgumentException("Координаты схемы выходят за диапазон Minecraft int: " + loaded.fileName);
            }
            BlockVector3 targetOrigin = BlockVector3.at((int) targetOriginX, (int) targetOriginY, (int) targetOriginZ);
            BlockVector3 targetMin = BlockVector3.at((int) targetMinX, (int) targetMinY, (int) targetMinZ);
            BlockVector3 targetMax = BlockVector3.at((int) targetMaxX, (int) targetMaxY, (int) targetMaxZ);
            validateBounds(world, targetMin, targetMax, loaded.fileName);
            if (index >= firstTerrainCheckIndex) validateBuildingTerrain(world, building);

            prepared.add(new PreparedBuilding(building, loaded.fileName, clipboard, targetOrigin,
                    targetMin, targetMax, loaded.expectedNonAir));
        }
        return prepared;
    }

    private void validateBuildingTerrain(World world, Building building) {
        long minX = (long) building.x - (building.width - 1L) / 2L;
        long minZ = (long) building.z - (building.length - 1L) / 2L;
        long endX = minX + building.width;
        long endZ = minZ + building.length;
        for (long x = minX; x < endX; x++) {
            for (long z = minZ; z < endZ; z++) {
                int blockX = (int) x;
                int blockZ = (int) z;
                int actualY = world.getHighestBlockYAt(blockX, blockZ, HeightMap.WORLD_SURFACE);
                if (actualY != building.y) {
                    throw new IllegalArgumentException("Рельеф мира не совпадает с планом под "
                            + building.schematicId + " в " + blockX + "," + blockZ
                            + ": ожидалась поверхность Y=" + building.y + ", получена Y=" + actualY + ".");
                }
                Material ground = world.getBlockAt(blockX, building.y, blockZ).getType();
                if (!ground.isSolid() || ground == Material.WATER) {
                    throw new IllegalArgumentException("Под основанием " + building.schematicId
                            + " отсутствует твёрдая сухая опора в " + blockX + "," + blockZ + ".");
                }
            }
        }
    }

    private void validateBounds(World world, BlockVector3 min, BlockVector3 max, String label) {
        if (min.getY() < world.getMinHeight() || max.getY() >= world.getMaxHeight()) {
            throw new IllegalArgumentException(label + " выходит за вертикальные границы мира.");
        }
        WorldBorder border = world.getWorldBorder();
        double half = border.getSize() / 2.0;
        double centerX = border.getCenter().getX();
        double centerZ = border.getCenter().getZ();
        if (min.getX() < centerX - half || (long) max.getX() + 1L > centerX + half
                || min.getZ() < centerZ - half || (long) max.getZ() + 1L > centerZ + half) {
            throw new IllegalArgumentException(label + " выходит за WorldBorder.");
        }
    }

    private void validateRoads(World world, SettlementPlan plan) {
        Set<String> footprint = new LinkedHashSet<>();
        for (Building building : plan.buildings) {
            long minX = (long) building.x - (building.width - 1L) / 2L;
            long minZ = (long) building.z - (building.length - 1L) / 2L;
            long endX = minX + building.width;
            long endZ = minZ + building.length;
            for (long x = minX; x < endX; x++) {
                for (long z = minZ; z < endZ; z++) footprint.add(key((int) x, (int) z));
            }
        }
        WorldBorder border = world.getWorldBorder();
        double half = border.getSize() / 2.0;
        double centerX = border.getCenter().getX();
        double centerZ = border.getCenter().getZ();
        for (RoadPoint road : plan.roads) {
            if (footprint.contains(key(road.x, road.z))) {
                throw new IllegalArgumentException("Дорожный маршрут пересекает footprint постройки: " + road.x + "," + road.z);
            }
            if (road.x < centerX - half || (long) road.x + 1L > centerX + half
                    || road.z < centerZ - half || (long) road.z + 1L > centerZ + half) {
                throw new IllegalArgumentException("Дорога выходит за WorldBorder.");
            }
            if (road.surfaceY < world.getMinHeight() || (long) road.surfaceY + 1L >= world.getMaxHeight()) {
                throw new IllegalArgumentException("Отметка дороги выходит за вертикальные границы мира.");
            }
            int actualSurfaceY = world.getHighestBlockYAt(road.x, road.z, HeightMap.WORLD_SURFACE);
            Block support = world.getBlockAt(road.x, road.surfaceY, road.z);
            Block target = world.getBlockAt(road.x, road.surfaceY + 1, road.z);
            if (!support.getType().isSolid()) {
                throw new IllegalArgumentException("Под дорожной клеткой нет твёрдой опоры: "
                        + road.x + "," + road.z + ".");
            }
            if (target.getType() == Material.COARSE_DIRT) {
                if (actualSurfaceY != road.surfaceY + 1) {
                    throw new IllegalArgumentException("Существующая дорожная клетка не совпадает с отметкой плана: "
                            + road.x + "," + road.z + ".");
                }
            } else {
                if (actualSurfaceY != road.surfaceY) {
                    throw new IllegalArgumentException("Поверхность под дорогой не совпадает с планом в "
                            + road.x + "," + road.z + ": ожидалась Y=" + road.surfaceY
                            + ", получена Y=" + actualSurfaceY + ".");
                }
                if (!target.getType().isAir() && !target.isPassable()) {
                    throw new IllegalArgumentException("Дорожная клетка занята блоком: "
                            + road.x + "," + road.z + ".");
                }
            }
        }
    }

    private void pasteAndVerify(World world, PreparedBuilding building) throws WorldEditException {
        try (EditSession session = WorldEdit.getInstance().newEditSession(BukkitAdapter.adapt(world))) {
            Operation operation = new ClipboardHolder(building.clipboard).createPaste(session)
                    .to(building.targetOrigin).ignoreAirBlocks(false).copyEntities(false).build();
            Operations.complete(operation);
        }

        long actualNonAir = 0;
        long checkedBlocks = 0;
        for (BlockVector3 source : building.clipboard.getRegion()) {
            BlockVector3 target = source.subtract(building.clipboard.getOrigin()).add(building.targetOrigin);
            var expectedData = BukkitAdapter.adapt(building.clipboard.getBlock(source));
            var actualData = world.getBlockAt(target.getX(), target.getY(), target.getZ()).getBlockData();
            if (!expectedData.equals(actualData)) {
                throw new IllegalStateException("Состояние блока не совпадает с clipboard " + building.fileName
                        + " в " + target + ": ожидалось " + expectedData.getAsString()
                        + ", получено " + actualData.getAsString() + ".");
            }
            checkedBlocks++;
            if (!"minecraft:air".equals(building.clipboard.getBlock(source).getBlockType().getId())) {
                actualNonAir++;
            }
        }
        if (actualNonAir != building.expectedNonAir || checkedBlocks != building.clipboard.getRegion().getVolume()) {
            throw new IllegalStateException("Проверка схемы " + building.fileName + " не пройдена: ожидалось "
                    + building.expectedNonAir + " непустых блоков, получено " + actualNonAir + ".");
        }
        plugin.getLogger().info("Placed and verified " + building.fileName + ": "
                + checkedBlocks + " block positions, " + actualNonAir + " non-air blocks at " + building.targetMin + ".");
    }

    private void placeRoadBlock(World world, RoadPoint point) {
        Material road = point.bridge ? Material.OAK_PLANKS : Material.COARSE_DIRT;
        Block surface = world.getBlockAt(point.x, point.surfaceY, point.z);
        if (!surface.getType().isSolid()) {
            throw new IllegalStateException("Под дорогой отсутствует твёрдая опора на " + point.x + "," + point.z);
        }
        Block target = world.getBlockAt(point.x, point.surfaceY + 1, point.z);
        int actualSurfaceY = world.getHighestBlockYAt(point.x, point.z, HeightMap.WORLD_SURFACE);
        if (target.getType() == road) {
            if (actualSurfaceY != point.surfaceY + 1) {
                throw new IllegalStateException("Уже размещённая дорога не совпадает с высотой плана на "
                        + point.x + "," + point.z + ".");
            }
            return;
        }
        if (actualSurfaceY != point.surfaceY) {
            throw new IllegalStateException("Рельеф под дорогой не совпадает с планом на "
                    + point.x + "," + point.z + ": ожидалась Y=" + point.surfaceY
                    + ", получена Y=" + actualSurfaceY + ".");
        }
        if (!target.getType().isAir() && !target.isPassable()) {
            throw new IllegalStateException("Дорога заблокирована на " + point.x + "," + point.z);
        }
        target.setType(road, false);
    }

    private SettlementPlan parsePlan(String json) {
        JsonObject root = JsonParser.parseString(json).getAsJsonObject();
        String schemaId = string(root, "schema_id");
        if (!"therian:settlement-plan".equals(schemaId)) {
            throw new IllegalArgumentException("Ожидается canonical schema_id=therian:settlement-plan.");
        }
        int schema = integer(root, "schema_version");
        if (schema != 2) throw new IllegalArgumentException("Поддерживается только schema_version=2.");
        String siteId = string(root, "site_id");
        if (!SAFE_ID.matcher(siteId).matches()) throw new IllegalArgumentException("Недопустимый site_id.");
        String type = string(root, "type");
        JsonObject center = object(root, "center");
        int centerX = integer(center, "x");
        int centerZ = integer(center, "z");
        int siteRadius = integer(root, "site_radius");
        if (siteRadius < 12 || siteRadius > 512) {
            throw new IllegalArgumentException("site_radius должен быть от 12 до 512 блоков.");
        }
        JsonObject publicSquare = object(root, "public_square");
        if (integer(publicSquare, "x") != centerX || integer(publicSquare, "z") != centerZ
                || integer(publicSquare, "clear_radius") != SettlementRoadContract.PLAZA_RADIUS) {
            throw new IllegalArgumentException("public_square должен совпадать с center и иметь clear_radius=9.");
        }
        JsonArray placements = array(root, "placements");
        if (placements.isEmpty() || placements.size() > 40) {
            throw new IllegalArgumentException("План должен содержать от 1 до 40 построек.");
        }
        JsonObject qa = object(root, "qa");
        if (integer(qa, "placed") != placements.size()) {
            throw new IllegalArgumentException("qa.placed не совпадает с количеством placements.");
        }
        for (String check : List.of("all_footprints_inside_terrain", "all_footprints_inside_site_radius",
                "all_placements_non_overlapping", "roads_avoid_building_footprints", "all_roads_inside_site_radius")) {
            JsonElement result = qa.get(check);
            if (result == null || !result.isJsonPrimitive() || !result.getAsJsonPrimitive().isBoolean()
                    || !result.getAsBoolean()) {
                throw new IllegalArgumentException("План не прошёл проверку QA: " + check);
            }
        }

        List<Building> buildings = new ArrayList<>();
        LinkedHashMap<String, RoadPoint> roads = new LinkedHashMap<>();
        for (JsonElement element : placements) {
            JsonObject item = element.getAsJsonObject();
            Building building = new Building(
                    string(item, "building_id"), integer(item, "x"), integer(item, "y"),
                    integer(item, "z"), integer(item, "width"), integer(item, "length")
            );
            if (building.width < 1 || building.length < 1
                    || (long) building.width * building.length > MAX_VOLUME) {
                throw new IllegalArgumentException("Некорректный или слишком большой footprint.");
            }
            long footprintMinX = (long) building.x - (building.width - 1L) / 2L;
            long footprintMinZ = (long) building.z - (building.length - 1L) / 2L;
            for (long footprintX = footprintMinX; footprintX < footprintMinX + building.width; footprintX++) {
                for (long footprintZ = footprintMinZ; footprintZ < footprintMinZ + building.length; footprintZ++) {
                    if (Math.hypot((double) (footprintX - centerX), (double) (footprintZ - centerZ)) > siteRadius) {
                        throw new IllegalArgumentException("Footprint выходит за site_radius: " + building.schematicId);
                    }
                }
            }
            JsonObject terrain = object(item, "terrain");
            int minGroundY = integer(terrain, "min_height");
            int maxGroundY = integer(terrain, "max_height");
            if (minGroundY != building.y || maxGroundY != building.y) {
                throw new IllegalArgumentException("Основание " + building.schematicId
                        + " должно стоять на ровной площадке: y/min_height/max_height должны совпадать.");
            }
            for (Building existing : buildings) {
                long aMinX = (long) building.x - (building.width - 1L) / 2L;
                long aMinZ = (long) building.z - (building.length - 1L) / 2L;
                long bMinX = (long) existing.x - (existing.width - 1L) / 2L;
                long bMinZ = (long) existing.z - (existing.length - 1L) / 2L;
                boolean overlap = aMinX < bMinX + existing.width && aMinX + building.width > bMinX
                        && aMinZ < bMinZ + existing.length && aMinZ + building.length > bMinZ;
                if (overlap) throw new IllegalArgumentException("Footprints пересекаются: " + building.schematicId);
            }
            buildings.add(building);
            JsonArray route = array(item, "road_connection");
            JsonArray elevations = array(item, "road_elevations");
            if (route.isEmpty()) throw new IllegalArgumentException("У постройки отсутствует соединение с дорожной сетью.");
            List<SettlementRoadContract.Point> routePoints = new ArrayList<>();
            if (route.size() > MAX_ROAD_BLOCKS) {
                throw new IllegalArgumentException("Дорожный маршрут превышает лимит " + MAX_ROAD_BLOCKS + " клеток.");
            }
            if (route.size() != elevations.size()) {
                throw new IllegalArgumentException("road_elevations должен содержать отметку для каждой точки маршрута.");
            }
            for (int index = 0; index < route.size(); index++) {
                JsonArray coords = route.get(index).getAsJsonArray();
                JsonArray elevation = elevations.get(index).getAsJsonArray();
                if (coords.size() != 2 || elevation.size() != 3) {
                    throw new IllegalArgumentException("Координаты дороги должны быть [x,z], отметка — [x,z,y].");
                }
                int x = integer(coords, 0);
                int z = integer(coords, 1);
                if (Math.hypot((double) ((long) x - centerX), (double) ((long) z - centerZ)) > siteRadius) {
                    throw new IllegalArgumentException("Дорожный маршрут выходит за site_radius.");
                }
                routePoints.add(new SettlementRoadContract.Point(x, z));
                int elevationX = integer(elevation, 0);
                int elevationZ = integer(elevation, 1);
                int surfaceY = integer(elevation, 2);
                if (x != elevationX || z != elevationZ) {
                    throw new IllegalArgumentException("Координаты road_elevations не совпадают с road_connection.");
                }
                if (index > 0) {
                    JsonArray previousCoords = route.get(index - 1).getAsJsonArray();
                    JsonArray previousElevation = elevations.get(index - 1).getAsJsonArray();
                    long distance = Math.abs((long) x - integer(previousCoords, 0))
                            + Math.abs((long) z - integer(previousCoords, 1));
                    if (distance != 1) throw new IllegalArgumentException("Дорожный маршрут должен состоять из соседних клеток.");
                    long grade = Math.abs((long) surfaceY - integer(previousElevation, 2));
                    if (grade > 1L) {
                        throw new IllegalArgumentException("Перепад высоты между соседними дорожными клетками не должен превышать 1 блок.");
                    }
                }
                RoadPoint point = new RoadPoint(x, z, surfaceY, false);
                RoadPoint previous = roads.putIfAbsent(key(x, z), point);
                if (previous != null && previous.surfaceY != surfaceY) {
                    throw new IllegalArgumentException("Несогласованные высоты повторяющейся точки дороги.");
                }
                if (roads.size() > MAX_ROAD_BLOCKS) {
                    throw new IllegalArgumentException("Суммарная дорожная сеть превышает лимит "
                            + MAX_ROAD_BLOCKS + " уникальных клеток.");
                }
            }
            SettlementRoadContract.validateRoute(
                    building.x, building.z, building.length, centerX, centerZ, routePoints);
            JsonArray bridgeCells = array(item, "bridge_cells");
            if (!bridgeCells.isEmpty()) {
                throw new IllegalArgumentException("План требует мост, но мостовые опоры и настил ещё не реализованы. Перестройте маршрут по суше.");
            }
            for (JsonElement pointElement : bridgeCells) {
                JsonArray coords = pointElement.getAsJsonArray();
                if (coords.size() != 2) throw new IllegalArgumentException("Координата моста должна быть [x,z].");
                int x = coords.get(0).getAsInt();
                int z = coords.get(1).getAsInt();
                RoadPoint previous = roads.get(key(x, z));
                if (previous == null) throw new IllegalArgumentException("Мост не входит в road_connection.");
                roads.put(key(x, z), new RoadPoint(x, z, previous.surfaceY, true));
            }
        }
        for (RoadPoint road : roads.values()) {
            for (Building building : buildings) {
                long minX = (long) building.x - (building.width - 1L) / 2L;
                long minZ = (long) building.z - (building.length - 1L) / 2L;
                if ((long) road.x >= minX && (long) road.x < minX + building.width
                        && (long) road.z >= minZ && (long) road.z < minZ + building.length) {
                    throw new IllegalArgumentException("Дорожная клетка пересекает footprint постройки "
                            + building.schematicId + ".");
                }
            }
        }
        for (RoadPoint road : roads.values()) {
            for (Building building : buildings) {
                long minX = (long) building.x - (building.width - 1L) / 2L;
                long minZ = (long) building.z - (building.length - 1L) / 2L;
                if ((long) road.x >= minX && (long) road.x < minX + building.width
                        && (long) road.z >= minZ && (long) road.z < minZ + building.length) {
                    throw new IllegalArgumentException("Дорожная клетка пересекает footprint постройки "
                            + building.schematicId + ".");
                }
            }
        }
        return new SettlementPlan(siteId, type, List.copyOf(buildings), List.copyOf(roads.values()));
    }

    private Progress loadProgress(String hash, UUID worldId)
            throws IOException, InvalidConfigurationException {
        File file = progressFile();
        if (!Files.exists(file.toPath(), LinkOption.NOFOLLOW_LINKS)) {
            return new Progress(0, 0, false, false, false);
        }
        YamlConfiguration yaml = new YamlConfiguration();
        try (var input = SchematicFiles.open(file, 16 * 1024L)) {
            byte[] checkpointBytes = input.readAllBytes();
            if (checkpointBytes.length == 0) {
                throw new IOException("Checkpoint is empty.");
            }
            yaml.loadFromString(new String(checkpointBytes, StandardCharsets.UTF_8));
        } catch (IOException | InvalidConfigurationException exception) {
            throw new IllegalStateException("Не удалось безопасно прочитать settlement-progress.yml. Проверьте мир вручную; checkpoint не будет сброшен автоматически.", exception);
        }
        if (!yaml.isString("plan_sha256") || !yaml.isString("world_uuid")
                || !yaml.isInt("next_building") || !yaml.isInt("next_road")
                || !yaml.isBoolean("complete")) {
            throw new IllegalStateException("Файл settlement-progress.yml не содержит обязательные поля checkpoint. Автоматическое продолжение запрещено.");
        }
        boolean buildingInProgress = false;
        if (yaml.contains("building_in_progress")) {
            if (!yaml.isBoolean("building_in_progress")) {
                throw new IllegalStateException("Поле building_in_progress в checkpoint должно быть boolean.");
            }
            buildingInProgress = yaml.getBoolean("building_in_progress");
        }

        SettlementProgressRecord stored = SettlementProgressRecord.validate(
                yaml.getString("plan_sha256"),
                yaml.getString("world_uuid"),
                yaml.getInt("next_building"),
                yaml.getInt("next_road"),
                yaml.getBoolean("complete"),
                buildingInProgress
        );
        boolean samePlanAndWorld = stored.planHash().equals(hash) && stored.worldId().equals(worldId);
        if (!samePlanAndWorld) {
            throw new IllegalStateException("Checkpoint относится к другому плану или миру. Сначала проверьте затронутый мир и удалите settlement-progress.yml вручную.");
        }
        return new Progress(stored.nextBuilding(), stored.nextRoad(), stored.complete(), true,
                stored.buildingInProgress());
    }

    private void saveProgress(String hash, UUID worldId, int nextBuilding, int nextRoad,
                              boolean complete, boolean buildingInProgress) throws IOException {
        YamlConfiguration yaml = new YamlConfiguration();
        yaml.set("plan_sha256", hash);
        yaml.set("world_uuid", worldId.toString());
        yaml.set("next_building", nextBuilding);
        yaml.set("next_road", nextRoad);
        yaml.set("complete", complete);
        yaml.set("building_in_progress", buildingInProgress);
        SettlementCheckpointFile.writeAtomically(
                progressFile().toPath(), yaml.saveToString());
    }

    private File progressFile() {
        return new File(plugin.getDataFolder(), "settlement-progress.yml");
    }

    private static String sha256(byte[] bytes) throws NoSuchAlgorithmException {
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(bytes);
        StringBuilder out = new StringBuilder();
        for (byte value : digest) out.append(String.format(Locale.ROOT, "%02x", value));
        return out.toString();
    }

    private static boolean fitsInt(long value) {
        return value >= Integer.MIN_VALUE && value <= Integer.MAX_VALUE;
    }

    private static String key(int x, int z) { return x + ":" + z; }
    private static JsonArray array(JsonObject object, String key) {
        JsonElement value = object.get(key);
        if (value == null || !value.isJsonArray()) throw new IllegalArgumentException("Поле " + key + " должно быть массивом.");
        return value.getAsJsonArray();
    }
    private static JsonObject object(JsonObject object, String key) {
        JsonElement value = object.get(key);
        if (value == null || !value.isJsonObject()) throw new IllegalArgumentException("Поле " + key + " должно быть объектом.");
        return value.getAsJsonObject();
    }
    private static String string(JsonObject object, String key) {
        JsonElement value = object.get(key);
        if (value == null || !value.isJsonPrimitive() || !value.getAsJsonPrimitive().isString()) {
            throw new IllegalArgumentException("Поле " + key + " должно быть строкой.");
        }
        return value.getAsString();
    }
    private static int integer(JsonArray array, int index) {
        if (index < 0 || index >= array.size()) {
            throw new IllegalArgumentException("В массиве отсутствует числовой элемент " + index + ".");
        }
        JsonElement value = array.get(index);
        if (!value.isJsonPrimitive() || !value.getAsJsonPrimitive().isNumber()) {
            throw new IllegalArgumentException("Элемент массива " + index + " должен быть целым числом.");
        }
        double number = value.getAsDouble();
        if (!Double.isFinite(number) || number != Math.rint(number)
                || number < Integer.MIN_VALUE || number > Integer.MAX_VALUE) {
            throw new IllegalArgumentException("Элемент массива " + index + " должен быть целым числом в диапазоне int.");
        }
        return (int) number;
    }
    private static int integer(JsonObject object, String key) {
        JsonElement value = object.get(key);
        if (value == null || !value.isJsonPrimitive() || !value.getAsJsonPrimitive().isNumber()) {
            throw new IllegalArgumentException("Поле " + key + " должно быть целым числом.");
        }
        double number = value.getAsDouble();
        if (!Double.isFinite(number) || number != Math.rint(number)
                || number < Integer.MIN_VALUE || number > Integer.MAX_VALUE) {
            throw new IllegalArgumentException("Поле " + key + " должно быть целым числом в диапазоне int.");
        }
        return (int) number;
    }

    private record LoadedSchematic(String fileName, Clipboard clipboard, long expectedNonAir) {}\n    private record Building(String schematicId, int x, int y, int z, int width, int length) {}
    private record RoadPoint(int x, int z, int surfaceY, boolean bridge) {}
    private record SettlementPlan(String siteId, String type, List<Building> buildings, List<RoadPoint> roads) {}
    private record PreparedBuilding(Building source, String fileName, Clipboard clipboard,
                                    BlockVector3 targetOrigin, BlockVector3 targetMin,
                                    BlockVector3 targetMax, long expectedNonAir) {}
    private record Progress(int nextBuilding, int nextRoad, boolean complete, boolean started,
                            boolean buildingInProgress) {}
}
