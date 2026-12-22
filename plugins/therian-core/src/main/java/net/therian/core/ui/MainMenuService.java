package net.therian.core.ui;

import net.kyori.adventure.text.Component;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.ItemMeta;

import java.util.List;

public final class MainMenuService {
    private static final int MENU_SIZE = 45;
    private final ProfileMenuService profileMenus;

    public MainMenuService(ProfileMenuService profileMenus) {
        this.profileMenus = profileMenus;
    }

    public void open(Player player) {
        MainMenuHolder holder = new MainMenuHolder();
        Inventory inventory = Bukkit.createInventory(holder, MENU_SIZE,
                Component.text("THERIAN | Путешествие"));
        holder.bind(inventory);

        ItemStack frame = item(Material.GRAY_STAINED_GLASS_PANE, " ", List.of());
        for (int slot = 0; slot < MENU_SIZE; slot++) {
            if (slot < 9 || slot >= 36 || slot % 9 == 0 || slot % 9 == 8) {
                inventory.setItem(slot, frame);
            }
        }

        inventory.setItem(4, item(Material.COMPASS, "THERIAN",
                List.of("Твой путь начинается здесь.", "Выбери нужный раздел.")));
        inventory.setItem(20, item(Material.PLAYER_HEAD, "Персонаж",
                List.of("Уровень, опыт и характеристики.", "Нажмите, чтобы открыть.")));
        inventory.setItem(22, item(Material.ENCHANTED_BOOK, "Навыки",
                List.of("Система навыков находится в разработке.")));
        inventory.setItem(24, item(Material.WRITABLE_BOOK, "Задания",
                List.of("Журнал заданий находится в разработке.")));
        inventory.setItem(30, item(Material.IRON_CHESTPLATE, "Экипировка",
                List.of("Управление экипировкой находится в разработке.")));
        inventory.setItem(32, item(Material.FILLED_MAP, "Мир",
                List.of("Карта и исследование мира находятся в разработке.")));
        inventory.setItem(34, item(Material.EMERALD, "Торговля",
                List.of("Торговля находится в разработке.")));
        inventory.setItem(40, item(Material.BARRIER, "Закрыть",
                List.of("Нажмите, чтобы закрыть меню.")));

        player.openInventory(inventory);
    }

    void openProfile(Player player) {
        profileMenus.open(player);
    }

    private static ItemStack item(Material material, String name, List<String> lore) {
        ItemStack stack = new ItemStack(material);
        ItemMeta meta = stack.getItemMeta();
        meta.displayName(Component.text(name));
        meta.lore(lore.stream().map(Component::text).toList());
        stack.setItemMeta(meta);
        return stack;
    }
}
