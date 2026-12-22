package net.therian.core.ui;

import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.inventory.InventoryDragEvent;

public final class ProfileMenuListener implements Listener {
    private static final int SKILLS_SLOT = 29;
    private static final int BACK_SLOT = 36;
    private static final int CLOSE_SLOT = 40;
    private final MainMenuService mainMenus;

    public ProfileMenuListener(MainMenuService mainMenus) {
        this.mainMenus = mainMenus;
    }

    @EventHandler
    public void onInventoryClick(InventoryClickEvent event) {
        if (!(event.getView().getTopInventory().getHolder(false) instanceof ProfileMenuHolder)) {
            return;
        }

        // Keep the screen read-only, including shift-click, hotbar swaps and creative clicks.
        event.setCancelled(true);
        if (event.getWhoClicked() instanceof Player player && event.getRawSlot() == SKILLS_SLOT) {
            mainMenus.openSkills(player);
        } else if (event.getRawSlot() == BACK_SLOT && event.getWhoClicked() instanceof Player player) {
            mainMenus.open(player);
        } else if (event.getRawSlot() == CLOSE_SLOT) {
            event.getWhoClicked().closeInventory();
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
