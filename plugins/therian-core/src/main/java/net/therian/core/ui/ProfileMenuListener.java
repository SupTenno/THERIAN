package net.therian.core.ui;

import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.inventory.InventoryDragEvent;

public final class ProfileMenuListener implements Listener {
    private static final int CLOSE_SLOT = 40;
    private final ProfileMenuService menus;

    public ProfileMenuListener(ProfileMenuService menus) {
        this.menus = menus;
    }

    @EventHandler
    public void onInventoryClick(InventoryClickEvent event) {
        if (!(event.getView().getTopInventory().getHolder(false) instanceof ProfileMenuHolder)) {
            return;
        }

        // Cancel all inventory interaction first; only explicit menu actions are handled.
        event.setCancelled(true);
        if (!(event.getWhoClicked() instanceof Player player)) {
            return;
        }

        int rawSlot = event.getRawSlot();
        if (rawSlot == CLOSE_SLOT) {
            player.closeInventory();
        } else if (rawSlot >= 21 && rawSlot <= 24) {
            menus.allocateAttribute(player, rawSlot);
        }
    }

    @EventHandler
    public void onInventoryDrag(InventoryDragEvent event) {
        if (!(event.getView().getTopInventory().getHolder(false) instanceof ProfileMenuHolder)) {
            return;
        }

        int topSize = event.getView().getTopInventory().getSize();
        if (event.getRawSlots().stream().anyMatch(slot -> slot < topSize)) {
            event.setCancelled(true);
        }
    }
}
