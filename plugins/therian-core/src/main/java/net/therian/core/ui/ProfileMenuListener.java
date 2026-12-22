package net.therian.core.ui;

import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.ClickType;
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
        if (!(event.getWhoClicked() instanceof Player player)
                || !isExplicitMenuClick(event.getClick())) {
            return;
        }

        int rawSlot = event.getRawSlot();
        if (rawSlot == CLOSE_SLOT) {
            menus.close(player);
        } else if (rawSlot >= 21 && rawSlot <= 24) {
            menus.allocateAttribute(player, rawSlot);
        }
    }

    static boolean isExplicitMenuClick(ClickType clickType) {
        return clickType == ClickType.LEFT || clickType == ClickType.RIGHT;
    }

    @EventHandler
    public void onInventoryDrag(InventoryDragEvent event) {
        if (event.getView().getTopInventory().getHolder(false) instanceof ProfileMenuHolder) {
            // Match click handling: no player-inventory rearrangement while this menu is open.
            event.setCancelled(true);
        }
    }
}
