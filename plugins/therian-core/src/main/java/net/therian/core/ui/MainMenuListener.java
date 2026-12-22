package net.therian.core.ui;

import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.inventory.InventoryCloseEvent;
import org.bukkit.event.inventory.InventoryDragEvent;
import org.bukkit.event.player.PlayerQuitEvent;

public final class MainMenuListener implements Listener {
    private final MainMenuService menus;
    private final MenuNavigationState navigation;

    public MainMenuListener(MainMenuService menus, MenuNavigationState navigation) {
        this.menus = menus;
        this.navigation = navigation;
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
    public void onInventoryClose(InventoryCloseEvent event) {
        Object holder = event.getView().getTopInventory().getHolder(false);
        if (holder instanceof MainMenuHolder
                || holder instanceof ProfileMenuHolder
                || holder instanceof SkillMenuHolder) {
            // Closing a THERIAN menu must cancel any profile/skill load still in flight.
            navigation.invalidate(event.getPlayer().getUniqueId());
        }
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent event) {
        navigation.invalidate(event.getPlayer().getUniqueId());
    }

    @EventHandler
    public void onInventoryDrag(InventoryDragEvent event) {
        if (event.getView().getTopInventory().getHolder(false) instanceof MainMenuHolder) {
            event.setCancelled(true);
        }
    }
}
