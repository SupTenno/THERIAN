package net.therian.core.ui;

import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerQuitEvent;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/**
 * Prevents delayed profile/skill snapshots from replacing a menu opened later.
 * All access is confined to the Bukkit server thread.
 */
public final class MenuNavigationTracker implements Listener {
    private final Map<UUID, Long> revisions = new HashMap<>();

    public long begin(Player player) {
        if (player == null) throw new IllegalArgumentException("player cannot be null");
        UUID playerId = player.getUniqueId();
        long revision = revisions.getOrDefault(playerId, 0L) + 1L;
        if (revision <= 0L) revision = 1L;
        revisions.put(playerId, revision);
        return revision;
    }

    public boolean isCurrent(Player player, long revision) {
        return player != null && revisions.getOrDefault(player.getUniqueId(), 0L) == revision;
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent event) {
        revisions.remove(event.getPlayer().getUniqueId());
    }
}
