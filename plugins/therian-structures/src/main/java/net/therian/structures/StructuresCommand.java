package net.therian.structures;

import com.sk89q.worldedit.EditSession;
import com.sk89q.worldedit.WorldEditException;
import com.sk89q.worldedit.WorldEdit;
import com.sk89q.worldedit.bukkit.BukkitAdapter;
import com.sk89q.worldedit.extent.clipboard.Clipboard;
import com.sk89q.worldedit.extent.clipboard.io.ClipboardFormat;
import com.sk89q.worldedit.extent.clipboard.io.ClipboardReader;
import com.sk89q.worldedit.function.operation.Operation;
import com.sk89q.worldedit.function.operation.Operations;
import com.sk89q.worldedit.math.BlockVector3;
import com.sk89q.worldedit.session.ClipboardHolder;
import org.bukkit.ChatColor;
import org.bukkit.Location;
import org.bukkit.World;
import org.bukkit.Bukkit;
import org.bukkit.command.Command;
import org.bukkit.command.CommandExecutor;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;

import java.io.File;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;

final class StructuresCommand implements CommandExecutor {
    private static final Pattern SAFE_ID = Pattern.compile("[a-z0-9_]{3,80}");
    private static final long MAX_VOLUME = 8_000L;
    private static final long MAX_FILE_BYTES = 32L * 1024L * 1024L;
    private final TherianStructuresPlugin plugin;

    StructuresCommand(TherianStructuresPlugin plugin) { this.plugin = plugin; }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        if (!sender.hasPermission("therian.structures.admin")) {
            sender.sendMessage(ChatColor.RED + "Недостаточно прав.");
            return true;
        }
        if (args.length == 1 && args[0].equalsIgnoreCase("list")) {
            list(sender);
            return true;
        }
        if (args.length == 1 && args[0].equalsIgnoreCase("validate")) {
            validate(sender);
            return true;
        }
        if (args.length == 3 && args[0].equalsIgnoreCase("build")) {
            buildSettlement(sender, args[1], args[2]);
            return true;
        }
        if (args.length != 5 || !args[0].equalsIgnoreCase("paste")) {
            sender.sendMessage(ChatColor.YELLOW + "Использование: /therianstructures list | validate | paste <id> <x> <y> <z> | build <world> <plan.json>");
            return true;
        }
        if (!(sender instanceof Player player)) {
            sender.sendMessage(ChatColor.RED + "Команду paste нужно выполнять игроком в целевом мире.");
            return true;
        }
        if (!plugin.getServer().getPluginManager().isPluginEnabled("WorldEdit")) {
            sender.sendMessage(ChatColor.RED + "Требуется WorldEdit Bukkit, совместимый с Paper 1.21.11 и Java 21 (проверенная версия 7.3.19).");
            return true;
        }
        String id = args[1].toLowerCase(Locale.ROOT);
        if (!SAFE_ID.matcher(id).matches()) {
            sender.sendMessage(ChatColor.RED + "Недопустимый ID схемы.");
            return true;
        }
        final int x, y, z;
        try {
            x = Integer.parseInt(args[2]); y = Integer.parseInt(args[3]); z = Integer.parseInt(args[4]);
        } catch (NumberFormatException ex) {
            sender.sendMessage(ChatColor.RED + "Координаты должны быть целыми числами.");
            return true;
        }
        World world = player.getWorld();
        if (y < world.getMinHeight() || y >= world.getMaxHeight()) {
            sender.sendMessage(ChatColor.RED + "Y выходит за границы мира.");
            return true;
        }
        final File schematicDirectory;
        final File file;
        try {
            if (Files.isSymbolicLink(plugin.getSchematicsDirectory().toPath())) {
                throw new IOException("Schematic directory must not be a symbolic link.");
            }
            schematicDirectory = plugin.getSchematicsDirectory().getCanonicalFile();
            File candidate = new File(schematicDirectory, id + ".schem");
            file = SchematicFiles.resolve(schematicDirectory, candidate);
        } catch (IOException exception) {
            sender.sendMessage(ChatColor.RED + "Не удалось проверить каталог схем.");
            plugin.getLogger().warning("Could not resolve schematic path: " + exception.getMessage());
            return true;
        }
        if (!file.getParentFile().equals(schematicDirectory) || !file.isFile()) {
            sender.sendMessage(ChatColor.RED + "Схема не найдена: " + id);
            return true;
        }
        paste(player, world, file, x, y, z);
        return true;
    }


    private void buildSettlement(CommandSender sender, String worldName, String planName) {
        if (!planName.matches("[a-zA-Z0-9_-]{1,64}\\.json")) {
            sender.sendMessage(ChatColor.RED + "Имя плана должно быть простым именем файла .json.");
            return;
        }
        World world = Bukkit.getWorld(worldName);
        if (world == null) {
            sender.sendMessage(ChatColor.RED + "Мир не загружен: " + worldName);
            return;
        }
        try {
            if (Files.isSymbolicLink(plugin.getPlansDirectory().toPath())) {
                throw new IOException("Settlement plans directory must not be a symbolic link.");
            }
            File directory = plugin.getPlansDirectory().getCanonicalFile();
            File candidate = new File(directory, planName);
            if (Files.isSymbolicLink(candidate.toPath())) {
                throw new IOException("Settlement plan must not be a symbolic link.");
            }
            File plan = candidate.getCanonicalFile();
            if (!plan.getParentFile().equals(directory) || !plan.isFile()) {
                sender.sendMessage(ChatColor.RED + "План не найден в plugins/THERIANStructures/plans: " + planName);
                return;
            }
            if (plan.length() <= 0 || plan.length() > 2L * 1024L * 1024L) {
                sender.sendMessage(ChatColor.RED + "Размер JSON-плана должен быть от 1 байта до 2 MiB.");
                return;
            }
            plugin.getSettlementBuildService().start(world, plan, sender);
        } catch (IOException exception) {
            plugin.getLogger().warning("Could not resolve settlement plan path: " + exception.getMessage());
            sender.sendMessage(ChatColor.RED + "Не удалось проверить путь к плану.");
        }
    }

    private void list(CommandSender sender) {
        final List<File> files;
        try {
            files = SchematicFiles.list(plugin.getSchematicsDirectory());
        } catch (IOException exception) {
            plugin.getLogger().warning("Could not list schematics: " + exception.getMessage());
            sender.sendMessage(ChatColor.RED + "Не удалось прочитать каталог схем.");
            return;
        }
        if (files.isEmpty()) {
            sender.sendMessage(ChatColor.YELLOW + "Подходящих схем нет. Поместите обычные .schem-файлы размером до 32 MiB в plugins/THERIANStructures/schematics.");
            return;
        }
        List<String> ids = files.stream()
                .map(file -> file.getName().substring(0, file.getName().length() - 6))
                .sorted()
                .toList();
        sender.sendMessage(ChatColor.GREEN + "Доступные схемы (" + ids.size() + "): " + String.join(", ", ids));
    }


    private void validate(CommandSender sender) {
        File[] files = plugin.getSchematicsDirectory().listFiles((dir, name) -> name.endsWith(".schem"));
        if (files == null || files.length == 0) {
            sender.sendMessage(ChatColor.YELLOW + "Нет схем для проверки.");
            return;
        }

        final File schematicDirectory;
        try {
            if (Files.isSymbolicLink(plugin.getSchematicsDirectory().toPath())) {
                throw new IOException("Schematic directory must not be a symbolic link.");
            }
            schematicDirectory = plugin.getSchematicsDirectory().getCanonicalFile();
        } catch (IOException exception) {
            plugin.getLogger().warning("Could not resolve schematic directory: " + exception.getMessage());
            sender.sendMessage(ChatColor.RED + "Не удалось проверить каталог схем.");
            return;
        }

        int validated = 0;
        boolean failed = false;
        for (File listedFile : files) {
            final File file;
            try {
                file = SchematicFiles.resolve(schematicDirectory, listedFile);
            } catch (IOException exception) {
                plugin.getLogger().warning("Rejected schematic path " + listedFile.getName() + ": " + exception.getMessage());
                sender.sendMessage(ChatColor.RED + "Недопустимый путь схемы: " + listedFile.getName());
                failed = true;
                continue;
            }
            if (!file.getParentFile().equals(schematicDirectory) || !file.isFile()) {
                sender.sendMessage(ChatColor.RED + "Схема должна быть обычным файлом внутри каталога: " + listedFile.getName());
                failed = true;
                continue;
            }
            long size = file.length();
            if (size <= 0 || size > MAX_FILE_BYTES) {
                sender.sendMessage(ChatColor.RED + "Недопустимый размер схемы (1 байт — 32 MiB): " + file.getName());
                failed = true;
                continue;
            }
            try {
                SchematicFiles.ValidatedData schematicData = SchematicFiles.readValidated(
                        file, MAX_FILE_BYTES, SchematicFiles.MAX_UNCOMPRESSED_BYTES);
                ClipboardFormat format = SchematicFiles.findFormat(schematicData.compressedBytes());
                if (format == null) {
                    sender.sendMessage(ChatColor.RED + "Неизвестный формат: " + file.getName());
                    failed = true;
                    continue;
                }
                try (var input = new ByteArrayInputStream(schematicData.compressedBytes());
                     ClipboardReader reader = format.getReader(input)) {
                    Clipboard clipboard = reader.read();
                    long volume = clipboard.getRegion().getVolume();
                    if (volume <= 0 || volume > MAX_VOLUME) {
                        sender.sendMessage(ChatColor.RED + "Недопустимый размер: " + file.getName());
                        failed = true;
                        continue;
                    }
                    validated++;
                }
            } catch (IOException | WorldEditException | RuntimeException ex) {
                plugin.getLogger().warning("Invalid schematic " + file.getName() + ": " + ex.getMessage());
                sender.sendMessage(ChatColor.RED + "Не удалось прочитать: " + file.getName());
                failed = true;
            }
        }
        if (failed) {
            sender.sendMessage(ChatColor.RED + "Schematic validation failed: " + validated + "/" + files.length + ".");
        } else {
            sender.sendMessage(ChatColor.GREEN + "Validated " + validated + " THERIAN schematics with WorldEdit.");
        }
    }

    private void paste(Player player, World world, File file, int x, int y, int z) {
        if (!file.isFile() || file.length() <= 0 || file.length() > MAX_FILE_BYTES) {
            player.sendMessage(ChatColor.RED + "Недопустимый размер или тип файла схемы (1 байт — 32 MiB).");
            return;
        }
        try {
            SchematicFiles.ValidatedData schematicData = SchematicFiles.readValidated(
                    file, MAX_FILE_BYTES, SchematicFiles.MAX_UNCOMPRESSED_BYTES);
            ClipboardFormat format = SchematicFiles.findFormat(schematicData.compressedBytes());
            if (format == null) {
                player.sendMessage(ChatColor.RED + "WorldEdit не распознал формат схемы.");
                return;
            }
            try (var input = new ByteArrayInputStream(schematicData.compressedBytes());
                 ClipboardReader reader = format.getReader(input)) {
                Clipboard clipboard = reader.read();
                long volume = clipboard.getRegion().getVolume();
                if (volume <= 0 || volume > MAX_VOLUME) {
                    player.sendMessage(ChatColor.RED + "Размер схемы превышает лимит " + MAX_VOLUME + " блоков.");
                    return;
                }
                BlockVector3 regionMin = clipboard.getRegion().getMinimumPoint();
                BlockVector3 regionMax = clipboard.getRegion().getMaximumPoint();
                BlockVector3 clipboardOrigin = clipboard.getOrigin();
                long minX = (long) x + regionMin.getX() - clipboardOrigin.getX();
                long minY = (long) y + regionMin.getY() - clipboardOrigin.getY();
                long minZ = (long) z + regionMin.getZ() - clipboardOrigin.getZ();
                long maxX = (long) x + regionMax.getX() - clipboardOrigin.getX();
                long maxY = (long) y + regionMax.getY() - clipboardOrigin.getY();
                long maxZ = (long) z + regionMax.getZ() - clipboardOrigin.getZ();
                if (!fitsInt(minX) || !fitsInt(minY) || !fitsInt(minZ)
                        || !fitsInt(maxX) || !fitsInt(maxY) || !fitsInt(maxZ)) {
                    player.sendMessage(ChatColor.RED + "Координаты схемы выходят за диапазон Minecraft int.");
                    return;
                }
                if (minY < world.getMinHeight() || maxY >= world.getMaxHeight()) {
                    player.sendMessage(ChatColor.RED + "Схема выходит за вертикальные границы мира.");
                    return;
                }
                Location borderCenter = world.getWorldBorder().getCenter();
                double borderHalf = world.getWorldBorder().getSize() / 2.0;
                if (minX < borderCenter.getX() - borderHalf || maxX + 1 > borderCenter.getX() + borderHalf
                        || minZ < borderCenter.getZ() - borderHalf || maxZ + 1 > borderCenter.getZ() + borderHalf) {
                    player.sendMessage(ChatColor.RED + "Схема выходит за границы WorldBorder.");
                    return;
                }
                // WorldEdit mutations are deliberately synchronous; the strict volume cap bounds admin edits.
                try (EditSession session = WorldEdit.getInstance().newEditSession(BukkitAdapter.adapt(world))) {
                    Operation operation = new ClipboardHolder(clipboard).createPaste(session)
                            .to(BlockVector3.at(x, y, z)).ignoreAirBlocks(false).copyEntities(false).build();
                    Operations.complete(operation);
                }
                player.sendMessage(ChatColor.GREEN + "Схема " + file.getName() + " размещена в " + x + " " + y + " " + z + ".");
            }
        } catch (IOException | WorldEditException | RuntimeException ex) {
            plugin.getLogger().severe("Could not paste schematic " + file.getName() + ": " + ex.getMessage());
            player.sendMessage(ChatColor.RED + "Не удалось разместить схему. Подробности записаны в журнал сервера.");
        }
    }

    static boolean fitsInt(long value) {
        return value >= Integer.MIN_VALUE && value <= Integer.MAX_VALUE;
    }
}
