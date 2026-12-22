package net.therian.core.ui;

import net.kyori.adventure.text.Component;
import net.therian.core.profile.PlayerProfile;
import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.ItemMeta;
import org.bukkit.plugin.Plugin;

import java.util.List;
import java.util.UUID;

public final class ProfileMenuService {
    private static final int MENU_SIZE = 45;
    private final Plugin plugin;
    private final ProfileService profiles;
    private final MenuNavigationTracker navigation;

    public ProfileMenuService(Plugin plugin, ProfileService profiles, MenuNavigationTracker navigation) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.navigation = navigation;
    }

    public void open(Player player) {
        UUID playerId = player.getUniqueId();
        String playerName = player.getName();
        long navigationRevision = navigation.begin(player.getUniqueId());
        profiles.snapshot(playerId, playerName).whenComplete((profile, error) -> {
            if (!plugin.isEnabled()) {
                return;
            }
            try {
                Bukkit.getScheduler().runTask(plugin, () -> {
                    Player online = Bukkit.getPlayer(playerId);
                    if (online == null || online != player || !navigation.isCurrent(playerId, navigationRevision)) {
                        return;
                    }
                    if (error != null || profile == null) {
                        online.sendMessage(Component.text(
                                "Не удалось открыть профиль. Сообщите администратору."));
                        String reason = error == null ? "Profile snapshot was null" : rootMessage(error);
                        plugin.getLogger().severe("Profile menu load failed for " + playerId + ": " + reason);
                        return;
                    }
                    online.openInventory(createInventory(profile));
                });
            } catch (RuntimeException exception) {
                // The plugin may begin shutting down between isEnabled() and runTask().
                if (plugin.isEnabled()) {
                    plugin.getLogger().warning("Could not schedule profile menu for " + playerId
                            + ": " + rootMessage(exception));
                }
            }
        });
    }

    private Inventory createInventory(PlayerProfile profile) {
        ProfileMenuHolder holder = new ProfileMenuHolder();
        Inventory inventory = Bukkit.createInventory(holder, MENU_SIZE,
                Component.text("THERIAN | Персонаж"));
        holder.bind(inventory);

        ItemStack frame = item(Material.GRAY_STAINED_GLASS_PANE, " ", List.of());
        for (int slot = 0; slot < MENU_SIZE; slot++) {
            if (slot < 9 || slot >= 36 || slot % 9 == 0 || slot % 9 == 8) {
                inventory.setItem(slot, frame);
            }
        }

        inventory.setItem(4, item(Material.NETHER_STAR, profile.playerName(),
                List.of("Уровень персонажа: " + profile.level(), "Идентификатор: " + profile.playerId())));

        long required = profile.experienceRequiredForNextLevel();
        inventory.setItem(20, item(Material.EXPERIENCE_BOTTLE, "Опыт",
                List.of("Текущий: " + profile.experience(),
                        "До следующего уровня: " + (required == 0 ? "Максимальный уровень" : required),
                        progress(profile.experience(), required))));

        inventory.setItem(21, item(Material.IRON_SWORD, "Сила",
                List.of("Текущее значение: " + profile.strength())));
        inventory.setItem(22, item(Material.SHIELD, "Живучесть",
                List.of("Текущее значение: " + profile.vitality())));
        inventory.setItem(23, item(Material.FEATHER, "Ловкость",
                List.of("Текущее значение: " + profile.agility())));
        inventory.setItem(24, item(Material.BOOK, "Интеллект",
                List.of("Текущее значение: " + profile.intelligence())));
        inventory.setItem(29, item(Material.ENCHANTED_BOOK, "Изученные навыки",
                List.of("Количество: " + profile.learnedSkills().size(),
                        "Нажмите, чтобы открыть каталог навыков.")));
        inventory.setItem(31, item(Material.IRON_SWORD, "Мастерство оружия",
                profile.weaponMastery().isEmpty()
                        ? List.of("Пока нет накопленного мастерства.")
                        : profile.weaponMastery().entrySet().stream()
                                .map(entry -> entry.getKey() + ": " + entry.getValue()).toList()));

        inventory.setItem(36, item(Material.ARROW, "Назад",
                List.of("Вернуться в главное меню.")));
        inventory.setItem(40, item(Material.BARRIER, "Закрыть",
                List.of("Нажмите, чтобы закрыть меню.")));
        return inventory;
    }

    private static ItemStack item(Material material, String name, List<String> lore) {
        ItemStack stack = new ItemStack(material);
        ItemMeta meta = stack.getItemMeta();
        meta.displayName(Component.text(name));
        meta.lore(lore.stream().map(Component::text).toList());
        stack.setItemMeta(meta);
        return stack;
    }

    private static String progress(long current, long required) {
        if (required <= 0) {
            return "Прогресс: максимальный уровень";
        }
        int filled = (int) Math.min(10, current * 10 / required);
        return "Прогресс: " + "■".repeat(filled) + "□".repeat(10 - filled);
    }

    private static String rootMessage(Throwable throwable) {
        Throwable current = throwable;
        while (current.getCause() != null) {
            current = current.getCause();
        }
        return current.getMessage() == null ? current.getClass().getSimpleName() : current.getMessage();
    }
}
