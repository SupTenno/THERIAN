package net.therian.core.profile;

import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.plugin.java.JavaPlugin;

import java.util.UUID;
import java.util.logging.Logger;

public final class ProfileListener implements Listener {
    private final Logger logger;
    private final ProfileService profiles;

    public ProfileListener(JavaPlugin plugin, ProfileService profiles) {
        this.logger = plugin.getLogger();
        this.profiles = profiles;
    }

    @EventHandler
    public void onPlayerJoin(PlayerJoinEvent event) {
        load(event.getPlayer());
    }

    /**
     * Loads a profile for a player who is already online when the plugin enables.
     * PlayerJoinEvent is not replayed during a plugin-only reload.
     */
    public void load(Player player) {
        UUID playerId = player.getUniqueId();
        String playerName = player.getName();
        profiles.load(playerId, playerName).whenComplete((profile, error) -> {
            if (error != null) {
                logger.severe("Не удалось загрузить профиль " + playerId + ": " + rootMessage(error));
            }
        });
    }

    @EventHandler
    public void onPlayerQuit(PlayerQuitEvent event) {
        UUID playerId = event.getPlayer().getUniqueId();
        profiles.unload(playerId).whenComplete((ignored, error) -> {
            if (error != null) {
                logger.severe("Не удалось выгрузить профиль " + playerId + ": " + rootMessage(error));
            }
        });
    }

    private static String rootMessage(Throwable throwable) {
        Throwable current = throwable;
        while (current.getCause() != null) {
            current = current.getCause();
        }
        return current.getMessage() == null ? current.getClass().getSimpleName() : current.getMessage();
    }
}
