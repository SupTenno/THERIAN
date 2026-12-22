package net.therian.core.ui;

import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.inventory.InventoryDragEvent;

public final class ProfileMenuListener implements Listener {
    private static final int SKILLS_SLOT = 31;
    private static final int BACK_SLOT = 36;
    private static final int CLOSE_SLOT = 40;

    private final ProfileMenuService profileMenus;
    private final MainMenuService mainMenus;

    public ProfileMenuListener(ProfileMenuService profileMenus, MainMenuService mainMenus) {
        this.profileMenus = profileMenus;
        this.mainMenus = mainMenus;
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
        } else if (rawSlot == BACK_SLOT) {
            mainMenus.open(player);
        } else if (rawSlot == SKILLS_SLOT) {
            mainMenus.openSkills(player);
        } else if (rawSlot >= 21 && rawSlot <= 24) {
            profileMenus.allocateAttribute(player, rawSlot);
        }
    }

    @EventHandler
    public void onInventoryDrag(InventoryDragEvent event) {
        if (event.getView().getTopInventory().getHolder(false) instanceof ProfileMenuHolder) {
            // No player-inventory rearrangement while this menu is open.
            event.setCancelled(true);
        }
    }
}
