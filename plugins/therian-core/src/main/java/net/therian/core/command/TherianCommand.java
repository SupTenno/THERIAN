package net.therian.core.command;

import net.kyori.adventure.text.Component;
import net.therian.core.profile.PlayerProfile;
import net.therian.core.profile.ProfileService;
import net.therian.core.ui.ProfileMenuService;
import org.bukkit.Bukkit;
import org.bukkit.command.Command;
import org.bukkit.command.CommandExecutor;
import org.bukkit.command.CommandSender;
import org.bukkit.command.TabCompleter;
import org.bukkit.scheduler.BukkitScheduler;
import org.bukkit.entity.Player;
import org.bukkit.plugin.java.JavaPlugin;

import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.logging.Logger;

public final class TherianCommand implements CommandExecutor, TabCompleter {
    private final JavaPlugin plugin;
    private final ProfileService profiles;
    private final ProfileMenuService profileMenus;
    private final BukkitScheduler scheduler;
    private final Logger logger;

    public TherianCommand(JavaPlugin plugin, ProfileService profiles, ProfileMenuService profileMenus) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.profileMenus = profileMenus;
        this.scheduler = plugin.getServer().getScheduler();
        this.logger = plugin.getLogger();
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        if (args.length == 0) {
            sender.sendMessage(Component.text("THERIAN Core " + plugin.getPluginMeta().getVersion()
                    + " — Paper 1.21.11"));
            sender.sendMessage(Component.text("Использование: /therian <profile|menu|xp>"));
            return true;
        }

        if (args[0].equalsIgnoreCase("profile")) {
            if (!(sender instanceof Player player)) {
                sender.sendMessage(Component.text("Эта команда доступна только игроку."));
                return true;
            }
            profileMenus.open(player);
            return true;
        }

        if (args[0].equalsIgnoreCase("menu")) {
            if (!(sender instanceof Player player)) {
                sender.sendMessage(Component.text("Эта команда доступна только игроку."));
                return true;
            }
            profileMenus.open(player);
            return true;
        }

        if (args[0].equalsIgnoreCase("xp")) {
            if (!sender.hasPermission("therian.admin")) {
                sender.sendMessage(Component.text("Недостаточно прав."));
                return true;
            }
            if (!(sender instanceof Player player) || args.length != 2) {
                sender.sendMessage(Component.text("Использование: /therian xp <количество> (в игре)"));
                return true;
            }

            long amount;
            try {
                amount = Long.parseLong(args[1]);
                if (amount < 1 || amount > 1_000_000) {
                    throw new NumberFormatException();
                }
            } catch (NumberFormatException exception) {
                sender.sendMessage(Component.text("Количество опыта должно быть от 1 до 1000000."));
                return true;
            }
            grantExperience(player.getUniqueId(), player.getName(), amount);
            return true;
        }

        sender.sendMessage(Component.text("Использование: /therian <profile|xp>"));
        return true;
    }

    @Override
    public List<String> onTabComplete(CommandSender sender, Command command, String alias, String[] args) {
        if (args.length == 1) {
            return List.of("profile", "menu", "xp").stream()
                    .filter(value -> value.startsWith(args[0].toLowerCase(Locale.ROOT)))
                    .filter(value -> !value.equals("xp") || sender.hasPermission("therian.admin"))
                    .toList();
        }
        return List.of();
    }

    private void showProfile(Player player) {
        UUID playerId = player.getUniqueId();
        profiles.load(playerId, player.getName()).whenComplete((profile, error) ->
                runForOnlinePlayer(playerId, online -> {
                    if (error != null) {
                        online.sendMessage(Component.text("Не удалось загрузить профиль. Сообщите администратору."));
                        logger.severe("Ошибка профиля " + playerId + ": " + rootMessage(error));
                        return;
                    }
                    sendProfile(online, profile);
                })
        );
    }

    private void grantExperience(UUID playerId, String playerName, long amount) {
        profiles.addExperience(playerId, playerName, amount).whenComplete((profile, error) ->
                runForOnlinePlayer(playerId, online -> {
                    if (error != null) {
                        online.sendMessage(Component.text("Не удалось начислить опыт."));
                        logger.severe("Ошибка начисления опыта " + playerId + ": " + rootMessage(error));
                        return;
                    }
                    online.sendMessage(Component.text("Начислено " + amount + " опыта."));
                    sendProfile(online, profile);
                })
        );
    }

    private void runForOnlinePlayer(UUID playerId, java.util.function.Consumer<Player> action) {
        try {
            scheduler.runTask(plugin, () -> {
                Player online = Bukkit.getPlayer(playerId);
                if (online != null) {
                    action.accept(online);
                }
            });
        } catch (RuntimeException exception) {
            logger.warning("Не удалось отправить ответ игроку " + playerId
                    + ": " + rootMessage(exception));
        }
    }

    private void sendProfile(Player player, PlayerProfile profile) {
        player.sendMessage(Component.text("=== Профиль THERIAN ==="));
        player.sendMessage(Component.text(profile.playerName() + " | Уровень " + profile.level()));
        player.sendMessage(Component.text("Опыт: " + profile.experience() + " / "
                + profile.experienceRequiredForNextLevel()));
        player.sendMessage(Component.text("Сила: " + profile.strength()
                + " | Живучесть: " + profile.vitality()));
        player.sendMessage(Component.text("Ловкость: " + profile.agility()
                + " | Интеллект: " + profile.intelligence()));
    }

    private static String rootMessage(Throwable throwable) {
        Throwable current = throwable;
        while (current.getCause() != null) {
            current = current.getCause();
        }
        return current.getMessage() == null ? current.getClass().getSimpleName() : current.getMessage();
    }
}
