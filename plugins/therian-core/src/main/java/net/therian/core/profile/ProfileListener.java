package net.therian.core.profile;

import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.plugin.java.JavaPlugin;

import java.util.UUID;
import java.util.concurrent.CompletionException;

public final class ProfileListener implements Listener {
    private final JavaPlugin plugin;
    private final ProfileService profiles;

    public ProfileListener(JavaPlugin plugin, ProfileService profiles) {
        this.plugin = plugin;
        this.profiles = profiles;
    }

    @EventHandler
    public void onPlayerJoin(PlayerJoinEvent event) {
        UUID playerId = event.getPlayer().getUniqueId();
        String playerName = event.getPlayer().getName();
        profiles.load(playerId, playerName).whenComplete((profile, error) -> {
            if (error != null && plugin.isEnabled()) {
                plugin.getLogger().severe("Не удалось загрузить профиль " + playerId + ": " + rootMessage(error));
            }
        });
    }

    @EventHandler
    public void onPlayerQuit(PlayerQuitEvent event) {
        UUID playerId = event.getPlayer().getUniqueId();
        profiles.unload(playerId).whenComplete((ignored, error) -> {
            if (error != null && plugin.isEnabled()) {
                plugin.getLogger().severe("Не удалось выгрузить профиль " + playerId + ": " + rootMessage(error));
            }
        });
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
