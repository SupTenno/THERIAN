package net.therian.core.ui;

import net.kyori.adventure.text.Component;
import org.bukkit.entity.HumanEntity;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.inventory.InventoryDragEvent;

public final class MainMenuListener implements Listener {
    private static final int PROFILE_SLOT = 20;
    private static final int CLOSE_SLOT = 40;
    private final MainMenuService menus;

    public MainMenuListener(MainMenuService menus) {
        this.menus = menus;
    }

    @EventHandler
    public void onInventoryClick(InventoryClickEvent event) {
        if (!(event.getView().getTopInventory().getHolder(false) instanceof MainMenuHolder)) {
            return;
        }

        // This is a navigation-only screen: no item movement is allowed.
        event.setCancelled(true);
        if (event.getRawSlot() < 0 || event.getRawSlot() >= event.getView().getTopInventory().getSize()) {
            return;
        }

        if (event.getRawSlot() == CLOSE_SLOT) {
            HumanEntity player = event.getWhoClicked();
            player.closeInventory();
        } else if (event.getRawSlot() == PROFILE_SLOT
                && event.getWhoClicked() instanceof org.bukkit.entity.Player player) {
            menus.openProfile(player);
        } else if (event.getWhoClicked() instanceof org.bukkit.entity.Player player) {
            int slot = event.getRawSlot();
            if (slot == 22 || slot == 24 || slot == 30 || slot == 32 || slot == 34) {
                player.sendMessage(Component.text("Этот раздел пока находится в разработке."));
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
