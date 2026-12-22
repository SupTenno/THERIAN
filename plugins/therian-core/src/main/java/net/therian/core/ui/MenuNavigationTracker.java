package net.therian.core.ui;

import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryCloseEvent;
import org.bukkit.event.inventory.InventoryOpenEvent;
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

    public long begin(UUID playerId) {
        if (playerId == null) throw new IllegalArgumentException("playerId cannot be null");
        long revision = revisions.getOrDefault(playerId, 0L) + 1L;
        if (revision <= 0L) revision = 1L;
        revisions.put(playerId, revision);
        return revision;
    }

    public boolean isCurrent(UUID playerId, long revision) {
        return playerId != null && revisions.getOrDefault(playerId, 0L) == revision;
    }

    public void forget(UUID playerId) {
        if (playerId != null) revisions.remove(playerId);
    }

    @EventHandler
    public void onInventoryOpen(InventoryOpenEvent event) {
        begin(event.getPlayer().getUniqueId());
    }

    @EventHandler
    public void onInventoryClose(InventoryCloseEvent event) {
        begin(event.getPlayer().getUniqueId());
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent event) {
        forget(event.getPlayer().getUniqueId());
    }
}
