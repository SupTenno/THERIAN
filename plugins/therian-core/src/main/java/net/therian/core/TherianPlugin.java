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
import org.bukkit.plugin.java.JavaPlugin;

import java.util.UUID;
import java.util.concurrent.CompletionException;

public final class TherianPlugin extends JavaPlugin implements Listener {
    private ProfileService profiles;
    private ProfileService.BackupBarrier backupBarrier;
    private volatile boolean backupBarrierPending;

    @Override
    public void onEnable() {
        profiles = new ProfileService(new ProfileStorage(getDataFolder().toPath().resolve("players")));
        getServer().getPluginManager().registerEvents(this, this);
        getLogger().info("THERIAN Core " + getPluginMeta().getVersion() + " загружен.");
    }

    @Override
    public void onDisable() {
        if (backupBarrier != null) {
            backupBarrier.close();
            backupBarrier = null;
        }
        if (profiles != null) {
            profiles.close();
        }
        getLogger().info("THERIAN Core остановлен.");
    }

    @EventHandler
    public void onPlayerJoin(PlayerJoinEvent event) {
        UUID playerId = event.getPlayer().getUniqueId();
        String playerName = event.getPlayer().getName();
        profiles.load(playerId, playerName).whenComplete((profile, error) -> {
            if (error != null) {
                getLogger().severe("Не удалось загрузить профиль " + playerId + ": " + rootMessage(error));
            }
        });
    }

    @Override
    public boolean onCommand(
            CommandSender sender,
            Command command,
            String label,
            String[] args
    ) {
        if (!command.getName().equalsIgnoreCase("therian")) {
            return false;
        }

        if (args.length == 0) {
            sender.sendMessage(Component.text(
                    "THERIAN Core " + getPluginMeta().getVersion() + " — Paper 1.21.11"
            ));
            sender.sendMessage(Component.text("Использование: /therian <profile|xp|backup>"));
            return true;
        }

        if (args[0].equalsIgnoreCase("backup")) {
            return backupCommand(sender, args);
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

        sender.sendMessage(Component.text("Использование: /therian <profile|xp|backup>"));
        return true;
    }

    private boolean backupCommand(CommandSender sender, String[] args) {
        if (!sender.hasPermission("therian.backup")) {
            sender.sendMessage(Component.text("Недостаточно прав."));
            return true;
        }
        if (args.length != 2) {
            sender.sendMessage(Component.text("Использование: /therian backup <begin|status|end>"));
            return true;
        }
        switch (args[1].toLowerCase(java.util.Locale.ROOT)) {
            case "begin" -> {
                if (backupBarrier != null || backupBarrierPending) {
                    sender.sendMessage(Component.text("BACKUP_BARRIER_ALREADY_ACTIVE"));
                    return true;
                }
                backupBarrierPending = true;
                sender.sendMessage(Component.text("BACKUP_BARRIER_PENDING"));
                profiles.beginBackupBarrier().whenComplete((barrier, error) ->
                        getServer().getScheduler().runTask(this, () -> {
                            backupBarrierPending = false;
                            if (error != null) {
                                getLogger().severe("Could not prepare profile backup barrier: " + rootMessage(error));
                                sender.sendMessage(Component.text("BACKUP_BARRIER_FAILED"));
                                return;
                            }
                            if (!isEnabled()) {
                                barrier.close();
                                return;
                            }
                            backupBarrier = barrier;
                            sender.sendMessage(Component.text("BACKUP_BARRIER_READY"));
                        })
                );
                return true;
            }
            case "status" -> {
                String status = backupBarrier != null ? "BACKUP_BARRIER_READY"
                        : backupBarrierPending ? "BACKUP_BARRIER_PENDING" : "BACKUP_BARRIER_INACTIVE";
                sender.sendMessage(Component.text(status));
                return true;
            }
            case "end" -> {
                if (backupBarrier == null) {
                    sender.sendMessage(Component.text("BACKUP_BARRIER_INACTIVE"));
                    return true;
                }
                backupBarrier.close();
                backupBarrier = null;
                sender.sendMessage(Component.text("BACKUP_BARRIER_RELEASED"));
                return true;
            }
            default -> {
                sender.sendMessage(Component.text("Использование: /therian backup <begin|status|end>"));
                return true;
            }
        }
    }

    private void showProfile(Player player) {
        UUID playerId = player.getUniqueId();
        String playerName = player.getName();
        profiles.load(playerId, playerName).whenComplete((profile, error) ->
                getServer().getScheduler().runTask(this, () -> {
                    Player online = Bukkit.getPlayer(playerId);
                    if (online == null) {
                        return;
                    }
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
                getServer().getScheduler().runTask(this, () -> {
                    Player online = Bukkit.getPlayer(playerId);
                    if (online == null) {
                        return;
                    }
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
        while ((current instanceof CompletionException || current.getCause() != null)
                && current.getCause() != null) {
            current = current.getCause();
        }
        return current.getMessage() == null ? current.getClass().getSimpleName() : current.getMessage();
    }
}
