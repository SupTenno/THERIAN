package net.therian.core.ui;

import net.kyori.adventure.text.Component;
import net.therian.core.profile.PlayerProfile;
import net.therian.core.profile.ProfileService;
import net.therian.core.skills.SkillDefinition;
import net.therian.core.skills.SkillLearningRules;
import net.therian.core.skills.SkillRegistry;
import net.therian.core.skills.SkillSource;
import net.therian.core.skills.TrainingDiscipline;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.ItemMeta;
import org.bukkit.plugin.Plugin;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

public final class SkillMenuService {
    private static final int MENU_SIZE = 54;
    private static final int SKILLS_PER_PAGE = 28;
    private final Plugin plugin;
    private final ProfileService profiles;
    private final SkillRegistry skills;
    private final MenuNavigationState navigation;

    public SkillMenuService(Plugin plugin, ProfileService profiles, SkillRegistry skills,
                            MenuNavigationState navigation) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.skills = skills;
        this.navigation = navigation;
    }

    public void open(Player player) {
        open(player, 0);
    }

    public void open(Player player, int requestedPage) {
        UUID playerId = player.getUniqueId();
        String playerName = player.getName();
        long requestId = navigation.begin(playerId);
        profiles.snapshot(playerId, playerName).whenComplete((profile, error) -> {
            if (!plugin.isEnabled()) {
                return;
            }
            try {
                Bukkit.getScheduler().runTask(plugin, () -> {
                    if (!plugin.isEnabled()) {
                        return;
                    }
                    if (!navigation.isCurrent(playerId, requestId)) {
                        return;
                    }
                    Player online = Bukkit.getPlayer(playerId);
                    if (online == null) {
                        return;
                    }
                    if (error != null || profile == null) {
                        online.sendMessage(Component.text("Не удалось загрузить список навыков."));
                        plugin.getLogger().warning("Skill menu load failed for " + playerId + ": "
                                + (error == null ? "empty profile" : rootMessage(error)));
                        return;
                    }
                    online.openInventory(createInventory(profile, requestedPage));
                });
            } catch (RuntimeException exception) {
                if (plugin.isEnabled()) {
                    plugin.getLogger().warning(
                            "Could not schedule skill menu for " + playerId + ": " + rootMessage(exception));
                }
            }
        });
    }

    private Inventory createInventory(PlayerProfile profile, int requestedPage) {
        List<SkillDefinition> catalogue = List.copyOf(skills.all());
        int pageCount = pageCountFor(catalogue.size());
        int page = Math.max(0, Math.min(requestedPage, pageCount - 1));
        SkillMenuHolder holder = new SkillMenuHolder(page, pageCount);
        Inventory inventory = Bukkit.createInventory(holder, MENU_SIZE,
                Component.text("THERIAN | Навыки"));
        holder.bind(inventory);

        ItemStack frame = item(Material.GRAY_STAINED_GLASS_PANE, " ", List.of());
        for (int slot = 0; slot < MENU_SIZE; slot++) {
            if (slot < 9 || slot >= 45 || slot % 9 == 0 || slot % 9 == 8) {
                inventory.setItem(slot, frame);
            }
        }

        inventory.setItem(4, item(Material.ENCHANTED_BOOK,
                "Навыки: " + profile.learnedSkills().size() + " изучено",
                List.of("Страница: " + (page + 1) + " / " + pageCount,
                        "Каталог берётся из реестра игровых умений.",
                        "Требования проверяются по данным персонажа.")));

        int start = page * SKILLS_PER_PAGE;
        int end = Math.min(start + SKILLS_PER_PAGE, catalogue.size());
        for (int index = start; index < end; index++) {
            SkillDefinition skill = catalogue.get(index);
            int slot = skillSlot(index - start);
            boolean learned = profile.learnedSkills().contains(skill.id());
            boolean available = SkillLearningRules.meetsRequirements(
                    profile, skill, profile.learnedSkills());
            Material icon = learned ? Material.LIME_DYE
                    : available ? Material.WRITABLE_BOOK : Material.GRAY_DYE;
            List<String> lore = new ArrayList<>();
            lore.add("Направление: " + disciplineName(skill.discipline()));
            lore.add("Источник: " + sourceName(skill.source()));
            lore.add("Уровень: " + profile.level() + " / требуется " + skill.requiredLevel());
            lore.add("Сила: " + profile.strength() + " / требуется " + skill.requiredStrength());
            lore.add("Ловкость: " + profile.agility() + " / требуется " + skill.requiredAgility());
            lore.add("Интеллект: " + profile.intelligence() + " / требуется " + skill.requiredIntelligence());
            if (!skill.prerequisites().isEmpty()) {
                lore.add("Предпосылки: " + String.join(", ", skill.prerequisites()));
            }
            lore.add(learned ? "Статус: изучено"
                    : available ? "Статус: требования выполнены"
                    : "Статус: требования не выполнены");
            if (!learned && skill.source() == SkillSource.GUILD) {
                lore.add("Обучение: найдите наставника этого направления.");
            } else if (!learned && skill.source() == SkillSource.SCROLL) {
                lore.add("Обучение: требуется соответствующий свиток.");
            } else if (!learned && skill.source() == SkillSource.QUEST) {
                lore.add("Получение через задания пока не подключено.");
            }
            inventory.setItem(slot, item(icon, skillName(skill.id()), lore));
            holder.add(slot, skill.id(), learned, available);
        }

        inventory.setItem(45, item(Material.ARROW, "Назад", List.of("Вернуться в главное меню.")));
        if (page > 0) {
            inventory.setItem(47, item(Material.SPECTRAL_ARROW, "Предыдущая страница",
                    List.of("Страница " + page + " / " + pageCount)));
        }
        inventory.setItem(49, item(Material.BARRIER, "Закрыть", List.of("Закрыть интерфейс.")));
        if (page + 1 < pageCount) {
            inventory.setItem(51, item(Material.SPECTRAL_ARROW, "Следующая страница",
                    List.of("Страница " + (page + 2) + " / " + pageCount)));
        }
        return inventory;
    }

    static int pageCountFor(int skillCount) {
        if (skillCount < 0) {
            throw new IllegalArgumentException("skillCount cannot be negative");
        }
        return Math.max(1, (int) (((long) skillCount + SKILLS_PER_PAGE - 1) / SKILLS_PER_PAGE));
    }

    static int skillSlot(int indexOnPage) {
        if (indexOnPage < 0 || indexOnPage >= SKILLS_PER_PAGE) {
            return -1;
        }
        int row = indexOnPage / 7;
        int column = indexOnPage % 7;
        return (row + 1) * 9 + column + 1;
    }

    static String skillName(String id) {
        String path = id.substring(id.indexOf(':') + 1);
        int slash = path.lastIndexOf('/');
        String name = slash >= 0 ? path.substring(slash + 1) : path;
        return switch (name) {
            case "power_strike" -> "Мощный удар";
            case "aimed_shot" -> "Прицельный выстрел";
            case "quick_cut" -> "Быстрый разрез";
            case "arcane_bolt" -> "Чародейский снаряд";
            case "wolf_call" -> "Призыв волка";
            default -> name.replace('_', ' ');
        };
    }

    static String disciplineName(TrainingDiscipline discipline) {
        return switch (discipline) {
            case WARRIOR -> "Воин";
            case ARCHER -> "Лучник";
            case ASSASSIN -> "Ассасин";
            case MAGE -> "Маг";
            case SUMMONER -> "Призыватель";
        };
    }

    private static String sourceName(SkillSource source) {
        return switch (source) {
            case GUILD -> "Гильдия / наставник";
            case SCROLL -> "Свиток";
            case QUEST -> "Задание (система не подключена)";
        };
    }

    private static ItemStack item(Material material, String name, List<String> lore) {
        ItemStack stack = new ItemStack(material);
        ItemMeta meta = stack.getItemMeta();
        meta.displayName(Component.text(name));
        meta.lore(lore.stream().map(Component::text).toList());
        stack.setItemMeta(meta);
        return stack;
    }

    private static String rootMessage(Throwable throwable) {
        Throwable current = throwable;
        while (current.getCause() != null) {
            current = current.getCause();
        }
        return current.getMessage() == null ? current.getClass().getSimpleName() : current.getMessage();
    }
}
