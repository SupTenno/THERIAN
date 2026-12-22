package net.therian.core.ui;

import net.kyori.adventure.text.Component;
import net.therian.core.BukkitThreadGuard;
import net.therian.core.profile.CharacterAttribute;
import net.therian.core.profile.InsufficientAttributePointsException;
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
import java.util.concurrent.CompletionException;
import java.util.logging.Level;

public final class ProfileMenuService {
    private static final int MENU_SIZE = 45;
    private final Plugin plugin;
    private final ProfileService profiles;

    public ProfileMenuService(Plugin plugin, ProfileService profiles) {
        this.plugin = plugin;
        this.profiles = profiles;
    }

    public void open(Player player) {
        BukkitThreadGuard.requirePrimaryThread("ProfileMenuService.open");
        if (player == null) throw new IllegalArgumentException("Player cannot be null");
        UUID playerId = player.getUniqueId();
        String playerName = player.getName();
        Inventory requestedInventory = player.getOpenInventory().getTopInventory();

        profiles.snapshot(playerId, playerName).whenComplete((profile, error) -> {
            if (error != null) {
                // Log storage failures before the session/view guard or Bukkit scheduling can suppress the GUI callback.
                plugin.getLogger().log(Level.SEVERE,
                        "Profile menu load failed for " + playerId, error);
            }
            runOnMainThread(playerId, player, online -> {
                if (!ProfileMenuRequestGuard.isSameSessionAndView(
                        player, online, requestedInventory,
                        online.getOpenInventory().getTopInventory())) {
                    return;
                }
                if (error != null || profile == null) {
                    online.sendMessage(Component.text(
                            "Не удалось открыть профиль. Сообщите администратору."));
                    return;
                }
                online.openInventory(createInventory(profile));
            });
        });
    }

    public void close(Player player) {
        BukkitThreadGuard.requirePrimaryThread("ProfileMenuService.close");
        if (player == null) {
            throw new IllegalArgumentException("Player cannot be null");
        }
        UUID playerId = player.getUniqueId();
        Inventory requestedInventory = player.getOpenInventory().getTopInventory();
        runOnMainThread(playerId, player, online -> {
            if (ProfileMenuRequestGuard.isSameSessionAndView(
                    player, online, requestedInventory,
                    online.getOpenInventory().getTopInventory())
                    && isProfileMenuOpen(online)) {
                online.closeInventory();
            }
        });
    }

    public void allocateAttribute(Player player, int rawSlot) {
        BukkitThreadGuard.requirePrimaryThread("ProfileMenuService.allocateAttribute");
        if (player == null) throw new IllegalArgumentException("Player cannot be null");
        CharacterAttribute attribute = switch (rawSlot) {
            case 21 -> CharacterAttribute.STRENGTH;
            case 22 -> CharacterAttribute.VITALITY;
            case 23 -> CharacterAttribute.AGILITY;
            case 24 -> CharacterAttribute.INTELLIGENCE;
            default -> null;
        };
        if (attribute == null) {
            return;
        }

        if (!isProfileMenuOpen(player)) {
            return;
        }
        UUID playerId = player.getUniqueId();
        String playerName = player.getName();
        Inventory requestedInventory = player.getOpenInventory().getTopInventory();
        profiles.allocateAttributePoint(playerId, playerName, attribute)
                .whenComplete((profile, error) -> {
                    Throwable cause = error == null ? null : rootCause(error);
                    if (error != null && !(cause instanceof InsufficientAttributePointsException)) {
                        // Log persistence failures even when the request's profile view is stale.
                        plugin.getLogger().log(Level.SEVERE,
                                "Attribute allocation failed for " + playerId, error);
                    }
                    runOnMainThread(playerId, player, online -> {
                        if (!ProfileMenuRequestGuard.isSameSessionAndView(
                                player, online, requestedInventory,
                                online.getOpenInventory().getTopInventory())
                                || !isProfileMenuOpen(online)) {
                            return;
                        }
                        if (error != null) {
                            Throwable cause = rootCause(error);
                            if (cause instanceof InsufficientAttributePointsException) {
                                online.sendMessage(Component.text("Нет свободных очков характеристик."));
                            } else {
                                online.sendMessage(Component.text(
                                        "Не удалось распределить очко. Сообщите администратору."));
                            }
                            if (isProfileMenuOpen(online)) {
                                open(online);
                            }
                            return;
                        }
                        online.sendMessage(Component.text("Очко распределено: " + attributeName(attribute) + "."));
                        if (isProfileMenuOpen(online)) {
                            online.openInventory(createInventory(profile));
                        }
                    });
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
                List.of("Уровень персонажа: " + profile.level())));

        long required = profile.experienceRequiredForNextLevel();
        inventory.setItem(20, item(Material.EXPERIENCE_BOTTLE, "Опыт",
                List.of("Текущий: " + profile.experience(),
                        "До следующего уровня: "
                                + (required == 0 ? "Максимальный уровень" : required),
                        progress(profile.experience(), required))));

        inventory.setItem(21, attributeItem(Material.IRON_SWORD, "Сила",
                profile.strength(), profile.unspentAttributePoints()));
        inventory.setItem(22, attributeItem(Material.SHIELD, "Живучесть",
                profile.vitality(), profile.unspentAttributePoints()));
        inventory.setItem(23, attributeItem(Material.FEATHER, "Ловкость",
                profile.agility(), profile.unspentAttributePoints()));
        inventory.setItem(24, attributeItem(Material.BOOK, "Интеллект",
                profile.intelligence(), profile.unspentAttributePoints()));

        inventory.setItem(30, item(Material.AMETHYST_SHARD, "Очки характеристик",
                List.of("Свободно: " + profile.unspentAttributePoints(),
                        "Нажмите на характеристику, чтобы потратить 1 очко.")));
        inventory.setItem(31, item(Material.ENCHANTED_BOOK, "Изученные навыки",
                List.of("Количество: " + profile.learnedSkills().size())));
        inventory.setItem(32, item(Material.IRON_CHESTPLATE, "Мастерство оружия",
                List.of("Освоено семейств: " + profile.weaponMastery().size())));

        inventory.setItem(40, item(Material.BARRIER, "Закрыть",
                List.of("Нажмите, чтобы закрыть меню.")));
        return inventory;
    }

    private static ItemStack attributeItem(
            Material material, String name, int value, int availablePoints) {
        String instruction = availablePoints > 0
                ? "Нажмите, чтобы увеличить на 1."
                : "Нет свободных очков.";
        return item(material, name, List.of("Текущее значение: " + value,
                "Свободных очков: " + availablePoints, instruction));
    }

    private static ItemStack item(Material material, String name, List<String> lore) {
        ItemStack stack = new ItemStack(material);
        ItemMeta meta = stack.getItemMeta();
        meta.displayName(Component.text(name));
        meta.lore(lore.stream().map(Component::text).toList());
        stack.setItemMeta(meta);
        return stack;
    }

    private static boolean isProfileMenuOpen(Player player) {
        return player.getOpenInventory().getTopInventory().getHolder(false) instanceof ProfileMenuHolder;
    }

    private void runOnMainThread(
            UUID playerId, Player expectedPlayer, java.util.function.Consumer<Player> action) {
        try {
            Bukkit.getScheduler().runTask(plugin, () -> {
                if (!plugin.isEnabled()) {
                    return;
                }
                Player online = Bukkit.getPlayer(playerId);
                if (ProfileMenuRequestGuard.isCurrentSession(expectedPlayer, online)) {
                    action.accept(online);
                }
            });
        } catch (RuntimeException exception) {
            plugin.getLogger().log(Level.WARNING,
                    "Could not schedule profile GUI update for " + playerId, exception);
        }
    }

    private static String progress(long current, long required) {
        if (required <= 0) {
            return "Прогресс: максимальный уровень";
        }
        int filled = (int) Math.min(10, current * 10 / required);
        return "Прогресс: " + "■".repeat(filled) + "□".repeat(10 - filled);
    }

    private static String attributeName(CharacterAttribute attribute) {
        return switch (attribute) {
            case STRENGTH -> "Сила";
            case VITALITY -> "Живучесть";
            case AGILITY -> "Ловкость";
            case INTELLIGENCE -> "Интеллект";
        };
    }

    private static Throwable rootCause(Throwable throwable) {
        Throwable current = throwable;
        while ((current instanceof CompletionException || current.getCause() != null)
                && current.getCause() != null) {
            current = current.getCause();
        }
        return current;
    }
}
