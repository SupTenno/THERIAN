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
    private final SkillMenuService skillMenus;
    private final MenuNavigationState navigation;

    public MainMenuService(ProfileMenuService profileMenus, SkillMenuService skillMenus,
                           MenuNavigationState navigation) {
        this.profileMenus = profileMenus;
        this.skillMenus = skillMenus;
        this.navigation = navigation;
    }

    public void open(Player player) {
        navigation.begin(player.getUniqueId());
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
                List.of("Персонаж и навыки.", "Разделы подключены к игровым данным.")));
        inventory.setItem(20, item(Material.PLAYER_HEAD, "Персонаж",
                List.of("Уровень, опыт и характеристики.", "Нажмите, чтобы открыть.")));
        inventory.setItem(24, item(Material.ENCHANTED_BOOK, "Навыки",
                List.of("Изученные умения, требования и способы получения.",
                        "Данные загружаются из системы навыков.")));
        inventory.setItem(40, item(Material.BARRIER, "Закрыть", List.of("Закрыть интерфейс.")));
        player.openInventory(inventory);
    }

    void openProfile(Player player) {
        profileMenus.open(player);
    }

    void openSkills(Player player) {
        skillMenus.open(player);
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
