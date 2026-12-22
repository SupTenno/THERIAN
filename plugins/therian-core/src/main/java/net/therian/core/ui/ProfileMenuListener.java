package net.therian.core.ui;

import org.bukkit.entity.HumanEntity;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.inventory.InventoryDragEvent;

public final class ProfileMenuListener implements Listener {
    private static final int CLOSE_SLOT = 40;

    @EventHandler
    public void onInventoryClick(InventoryClickEvent event) {
        if (!(event.getView().getTopInventory().getHolder(false) instanceof ProfileMenuHolder)) {
            return;
        }
        // Keep the screen read-only, including shift-click, hotbar swaps and creative clicks.
        event.setCancelled(true);
        if (event.getRawSlot() == CLOSE_SLOT) {
            HumanEntity player = event.getWhoClicked();
            player.closeInventory();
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
