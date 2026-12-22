package net.therian.core;

import net.kyori.adventure.text.Component;
import net.therian.core.profile.PlayerProfile;
import net.therian.core.profile.ProfileService;
import net.therian.core.profile.ProfileStorage;
import org.bukkit.Bukkit;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.plugin.java.JavaPlugin;

import java.nio.file.Path;
import java.time.Duration;
import java.util.UUID;
import java.util.concurrent.CompletionException;

public final class TherianPlugin extends JavaPlugin implements Listener {
    private ProfileService profiles;

    @Override
    public void onEnable() {
        saveDefaultConfig();
        String storageDirectory = getConfig().getString("profiles.directory", "players");
        Path dataDirectory = getDataFolder().toPath().toAbsolutePath().normalize();
        Path storagePath = dataDirectory.resolve(storageDirectory).normalize();
        if (!storagePath.startsWith(dataDirectory)) {
            throw new IllegalArgumentException("profiles.directory must stay inside the THERIAN data folder");
        }
        long shutdownTimeout = getConfig().getLong("profiles.shutdown-timeout-seconds", 30L);
        if (shutdownTimeout < 5 || shutdownTimeout > 120) {
            getLogger().warning("profiles.shutdown-timeout-seconds вне диапазона 5..120; используется 30.");
            shutdownTimeout = 30;
        }

        profiles = new ProfileService(
                new ProfileStorage(storagePath),
                Duration.ofSeconds(shutdownTimeout)
        );
        getServer().getPluginManager().registerEvents(this, this);
        getLogger().info("THERIAN Core " + getPluginMeta().getVersion() + " загружен.");
    }

    @Override
    public void onDisable() {
        if (profiles != null) {
            try {
                profiles.close();
            } catch (RuntimeException exception) {
                getLogger().severe("Ошибка завершения THERIAN Core: " + rootMessage(exception));
            }
        }
        getLogger().info("THERIAN Core остановлен.");
    }

    @EventHandler
    public void onPlayerJoin(PlayerJoinEvent event) {
        Player player = event.getPlayer();
        UUID playerId = player.getUniqueId();
        profiles.load(playerId, player.getName()).whenComplete((profile, error) -> {
            if (error != null) {
                getLogger().severe("Не удалось загрузить профиль " + playerId + ": " + rootMessage(error));
            }
        });
    }

    @EventHandler
    public void onPlayerQuit(PlayerQuitEvent event) {
        UUID playerId = event.getPlayer().getUniqueId();
        profiles.unload(playerId).whenComplete((ignored, error) -> {
            if (error != null) {
                getLogger().severe("Не удалось выгрузить профиль " + playerId + ": " + rootMessage(error));
            }
        });
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        if (!command.getName().equalsIgnoreCase("therian")) {
            return false;
        }

        if (args.length == 0) {
            sender.sendMessage(Component.text("THERIAN Core " + getPluginMeta().getVersion()
                    + " — Paper 1.21.11"));
            sender.sendMessage(Component.text("Использование: /therian <profile|xp>"));
            return true;
        }

        if (args[0].equalsIgnoreCase("profile")) {
            if (!(sender instanceof Player player)) {
                sender.sendMessage(Component.text("Эта команда доступна только игроку."));
                return true;
            }
            showProfile(player);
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

    private void showProfile(Player player) {
        UUID playerId = player.getUniqueId();
        profiles.load(playerId, player.getName()).whenComplete((profile, error) ->
                runForOnlinePlayer(playerId, online -> {
                    if (error != null) {
                        online.sendMessage(Component.text("Не удалось загрузить профиль. Сообщите администратору."));
                        getLogger().severe("Ошибка профиля " + playerId + ": " + rootMessage(error));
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
                        getLogger().severe("Ошибка начисления опыта " + playerId + ": " + rootMessage(error));
                        return;
                    }
                    online.sendMessage(Component.text("Начислено " + amount + " опыта."));
                    sendProfile(online, profile);
                })
        );
    }

    private void runForOnlinePlayer(UUID playerId, java.util.function.Consumer<Player> action) {
        if (!isEnabled()) {
            return;
        }
        try {
            getServer().getScheduler().runTask(this, () -> {
                Player online = Bukkit.getPlayer(playerId);
                if (online != null) {
                    action.accept(online);
                }
            });
        } catch (IllegalStateException exception) {
            if (isEnabled()) {
                throw exception;
            }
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
        while (current.getCause() != null
                && (current instanceof CompletionException || current.getCause() != null)) {
            current = current.getCause();
        }
        return current.getMessage() == null ? current.getClass().getSimpleName() : current.getMessage();
    }
}
