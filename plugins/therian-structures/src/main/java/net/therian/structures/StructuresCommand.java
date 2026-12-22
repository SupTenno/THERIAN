package net.therian.structures;

import com.sk89q.worldedit.EditSession;
import com.sk89q.worldedit.WorldEditException;
import com.sk89q.worldedit.WorldEdit;
import com.sk89q.worldedit.bukkit.BukkitAdapter;
import com.sk89q.worldedit.extent.clipboard.Clipboard;
import com.sk89q.worldedit.extent.clipboard.io.ClipboardFormat;
import com.sk89q.worldedit.extent.clipboard.io.ClipboardFormats;
import com.sk89q.worldedit.extent.clipboard.io.ClipboardReader;
import com.sk89q.worldedit.function.operation.Operation;
import com.sk89q.worldedit.function.operation.Operations;
import com.sk89q.worldedit.math.BlockVector3;
import com.sk89q.worldedit.session.ClipboardHolder;
import org.bukkit.ChatColor;
import org.bukkit.Location;
import org.bukkit.World;
import org.bukkit.command.Command;
import org.bukkit.command.CommandExecutor;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;

import java.io.File;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;
import java.util.stream.Collectors;

final class StructuresCommand implements CommandExecutor {
    private static final Pattern SAFE_ID = Pattern.compile("[a-z0-9_]{3,80}");
    private static final long MAX_VOLUME = 40_000L;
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
        if (args.length == 2 && args[0].equalsIgnoreCase("place-plan")) {
            if (!(sender instanceof Player player)) {
                sender.sendMessage(ChatColor.RED + "Размещение поселения нужно запускать игроком в целевом мире.");
                return true;
            }
            plugin.getSettlementPlacement().start(player, args[1].toLowerCase(Locale.ROOT));
            return true;
        }
        if (args.length != 5 || !args[0].equalsIgnoreCase("paste")) {
            sender.sendMessage(ChatColor.YELLOW + "Использование: /therianstructures list | validate | paste <id> <x> <y> <z> | place-plan <plan-id>");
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
            schematicDirectory = plugin.getSchematicsDirectory().getCanonicalFile();
            file = PlacementPlanFiles.resolveRegularChild(
                    schematicDirectory.toPath(), id + ".schem").toFile();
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

    private void list(CommandSender sender) {
        File[] files = plugin.getSchematicsDirectory().listFiles((dir, name) -> name.endsWith(".schem"));
        if (files == null || files.length == 0) {
            sender.sendMessage(ChatColor.YELLOW + "Схем пока нет. Поместите .schem в plugins/THERIANStructures/schematics.");
            return;
        }
        List<String> ids = Arrays.stream(files).map(f -> f.getName().substring(0, f.getName().length() - 6))
                .sorted(Comparator.naturalOrder()).collect(Collectors.toList());
        sender.sendMessage(ChatColor.GREEN + "Доступные схемы (" + ids.size() + "): " + String.join(", ", ids));
    }


    private void validate(CommandSender sender) {
        File[] files = plugin.getSchematicsDirectory().listFiles((dir, name) -> name.endsWith(".schem"));
        if (files == null || files.length == 0) {
            sender.sendMessage(ChatColor.YELLOW + "Нет схем для проверки.");
            return;
        }
        int validated = 0;
        boolean failed = false;
        for (File file : files) {
            if (file.length() > MAX_FILE_BYTES) {
                sender.sendMessage(ChatColor.RED + "Файл схемы превышает лимит 32 MiB: " + file.getName());
                failed = true;
                continue;
            }
            ClipboardFormat format = ClipboardFormats.findByFile(file);
            if (format == null) {
                sender.sendMessage(ChatColor.RED + "Неизвестный формат: " + file.getName());
                failed = true;
                continue;
            }
            try {
                Clipboard clipboard = readClipboard(file, format);
                long volume = clipboard.getRegion().getVolume();
                if (volume <= 0 || volume > MAX_VOLUME) {
                    sender.sendMessage(ChatColor.RED + "Недопустимый размер: " + file.getName());
                    failed = true;
                    continue;
                }
                validated++;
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

    private static Clipboard readClipboard(File file, ClipboardFormat format)
            throws IOException, WorldEditException {
        byte[] schematicBytes = PlacementPlanFiles.read(file.toPath(), MAX_FILE_BYTES);
        try (ClipboardReader reader = format.getReader(new ByteArrayInputStream(schematicBytes))) {
            return reader.read();
        }
    }

    private void paste(Player player, World world, File file, int x, int y, int z) {
        if (file.length() > MAX_FILE_BYTES) {
            player.sendMessage(ChatColor.RED + "Файл схемы превышает лимит 32 MiB.");
            return;
        }
        ClipboardFormat format = ClipboardFormats.findByFile(file);
        if (format == null) {
            player.sendMessage(ChatColor.RED + "WorldEdit не распознал формат схемы.");
            return;
        }
        try {
            Clipboard clipboard = readClipboard(file, format);
            long volume = clipboard.getRegion().getVolume();
            int structureWidth = clipboard.getRegion().getWidth();
            int structureHeight = clipboard.getRegion().getHeight();
            int structureLength = clipboard.getRegion().getLength();
            if (volume <= 0 || volume > MAX_VOLUME) {
                player.sendMessage(ChatColor.RED + "Размер схемы превышает лимит " + MAX_VOLUME + " блоков.");
                return;
            }
            long maxY = (long) y + structureHeight - 1L;
            if (maxY >= world.getMaxHeight()) {
                player.sendMessage(ChatColor.RED + "Схема выходит за верхнюю границу мира.");
                return;
            }
            Location borderCenter = world.getWorldBorder().getCenter();
            double borderHalf = world.getWorldBorder().getSize() / 2.0;
            long maxX = (long) x + structureWidth - 1L;
            long maxZ = (long) z + structureLength - 1L;
            if (x < borderCenter.getX() - borderHalf || maxX >= borderCenter.getX() + borderHalf
                    || z < borderCenter.getZ() - borderHalf || maxZ >= borderCenter.getZ() + borderHalf) {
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
        } catch (IOException | WorldEditException | RuntimeException ex) {
            plugin.getLogger().severe("Could not paste schematic " + file.getName() + ": " + ex.getMessage());
            player.sendMessage(ChatColor.RED + "Не удалось разместить схему. Подробности записаны в журнал сервера.");
        }
    }
}
