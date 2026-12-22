package net.therian.core.ui;

import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.inventory.InventoryDragEvent;

public final class MainMenuListener implements Listener {
    private final MainMenuService menus;

    public MainMenuListener(MainMenuService menus) {
        this.menus = menus;
    }

    @EventHandler
    public void onInventoryClick(InventoryClickEvent event) {
        if (!(event.getView().getTopInventory().getHolder(false) instanceof MainMenuHolder)) {
            return;
        }
        event.setCancelled(true);
        int rawSlot = event.getRawSlot();
        if (rawSlot < 0 || rawSlot >= event.getView().getTopInventory().getSize()) {
            return;
        }
        if (rawSlot == 40) {
            event.getWhoClicked().closeInventory();
        } else if (event.getWhoClicked() instanceof Player player) {
            if (rawSlot == 20) {
                menus.openProfile(player);
            } else if (rawSlot == 24) {
                menus.openSkills(player);
            }
        }
    }

    @EventHandler
    public void onInventoryDrag(InventoryDragEvent event) {
        if (event.getView().getTopInventory().getHolder(false) instanceof MainMenuHolder) {
            event.setCancelled(true);
        }
    }
}
