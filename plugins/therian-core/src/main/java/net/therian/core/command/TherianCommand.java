package net.therian.core.command;

import net.kyori.adventure.text.Component;
import net.therian.core.profile.PlayerProfile;
import net.therian.core.profile.ProfileService;
import net.therian.core.skills.MentorListener;
import net.therian.core.skills.SkillCombatService;
import net.therian.core.skills.SkillDefinition;
import net.therian.core.skills.SkillRegistry;
import net.therian.core.skills.SkillScrollFactory;
import net.therian.core.skills.SkillSource;
import net.therian.core.skills.TrainingDiscipline;
import net.therian.core.skills.TrainingTransactionRecord;
import net.therian.core.skills.TrainingTransactionService;
import net.therian.core.ui.MainMenuService;
import net.therian.core.ui.ProfileMenuService;
import net.therian.core.ui.SkillMenuService;
import org.bukkit.Bukkit;
import org.bukkit.command.Command;
import org.bukkit.command.CommandExecutor;
import org.bukkit.command.CommandSender;
import org.bukkit.command.TabCompleter;
import org.bukkit.entity.Player;
import org.bukkit.entity.Villager;
import org.bukkit.inventory.ItemStack;
import org.bukkit.plugin.java.JavaPlugin;
import org.bukkit.scheduler.BukkitScheduler;

import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.logging.Logger;

public final class TherianCommand implements CommandExecutor, TabCompleter {
    private final JavaPlugin plugin;
    private final ProfileService profiles;
    private final SkillRegistry skills;
    private final SkillCombatService combat;
    private final MentorListener mentors;
    private final SkillScrollFactory scrolls;
    private final ProfileMenuService profileMenus;
    private final MainMenuService mainMenus;
    private final SkillMenuService skillMenus;
    private final TrainingTransactionService trainingTransactions;
    private final BukkitScheduler scheduler;
    private final Logger logger;

    public TherianCommand(JavaPlugin plugin, ProfileService profiles, SkillRegistry skills,
                          SkillCombatService combat, MentorListener mentors, SkillScrollFactory scrolls,
                          ProfileMenuService profileMenus, MainMenuService mainMenus, SkillMenuService skillMenus,
                          TrainingTransactionService trainingTransactions) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.skills = skills;
        this.combat = combat;
        this.mentors = mentors;
        this.scrolls = scrolls;
        this.profileMenus = profileMenus;
        this.mainMenus = mainMenus;
        this.skillMenus = skillMenus;
        this.trainingTransactions = trainingTransactions;
        this.scheduler = plugin.getServer().getScheduler();
        this.logger = plugin.getLogger();
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        if (args.length == 0) {
            sender.sendMessage(Component.text("THERIAN Core " + plugin.getPluginMeta().getVersion()
                    + " — Paper 1.21.11"));
            sender.sendMessage(Component.text("Использование: /therian <menu|profile|skills|xp|cast|mentor|scroll|recovery>"));
            return true;
        }

        if (args[0].equalsIgnoreCase("menu")) {
            if (!(sender instanceof Player player)) {
                sender.sendMessage(Component.text("Эта команда доступна только игроку."));
                return true;
            }
            mainMenus.open(player);
            return true;
        }

        if (args[0].equalsIgnoreCase("skills")) {
            if (!(sender instanceof Player player)) {
                sender.sendMessage(Component.text("Эта команда доступна только игроку."));
                return true;
            }
            skillMenus.open(player);
            return true;
        }

        if (args[0].equalsIgnoreCase("profile")) {
            if (!(sender instanceof Player player)) {
                sender.sendMessage(Component.text("Эта команда доступна только игроку."));
                return true;
            }
            profileMenus.open(player);
            return true;
        }

        if (args[0].equalsIgnoreCase("xp")) {
            if (!sender.hasPermission("therian.admin")) {
                sender.sendMessage(Component.text("Недостаточно прав."));
                return true;
            }
            if (!(sender instanceof Player player) || args.length != 2) {
                sender.sendMessage(Component.text("Использование: /therian xp <количество> (в игре)"));
                return true;
            }
            long amount;
            try {
                amount = Long.parseLong(args[1]);
                if (amount < 1 || amount > 1_000_000) throw new NumberFormatException();
            } catch (NumberFormatException exception) {
                sender.sendMessage(Component.text("Количество опыта должно быть от 1 до 1000000."));
                return true;
            }
            grantExperience(player.getUniqueId(), player.getName(), amount);
            return true;
        }

        if (args[0].equalsIgnoreCase("recovery")) {
            if (!sender.hasPermission("therian.admin")) {
                sender.sendMessage(Component.text("Недостаточно прав."));
                return true;
            }
            if (args.length != 2) {
                sender.sendMessage(Component.text("Использование: /therian recovery <player-uuid>"));
                return true;
            }
            UUID playerId;
            try {
                playerId = UUID.fromString(args[1]);
            } catch (IllegalArgumentException exception) {
                sender.sendMessage(Component.text("Укажите корректный UUID игрока."));
                return true;
            }
            trainingTransactions.findUnresolved(playerId).whenComplete((records, error) ->
                    runForSender(sender, () -> {
                        if (error != null) {
                            sender.sendMessage(Component.text("Не удалось прочитать журнал обучения."));
                            logger.severe("Не удалось прочитать training journal " + playerId + ": " + rootMessage(error));
                            return;
                        }
                        if (records.isEmpty()) {
                            sender.sendMessage(Component.text("Для игрока " + playerId + " нет незавершённых транзакций."));
                            return;
                        }
                        sender.sendMessage(Component.text("Незавершённые транзакции обучения: " + records.size()));
                        for (TrainingTransactionRecord record : records) {
                            sender.sendMessage(Component.text(
                                    record.transactionId() + " | " + record.state() + " | " + record.skillId()
                                            + " | " + record.source() + " | " + record.resourceKind()
                                            + " x" + record.resourceAmount()));
                            sender.sendMessage(Component.text("Причина: " + record.lastReason()));
                        }
                    }));
            return true;
        }

        if (args[0].equalsIgnoreCase("cast")) {
            if (!(sender instanceof Player player) || args.length != 2) {
                sender.sendMessage(Component.text("Использование: /therian cast <skill-id>"));
                return true;
            }
            SkillDefinition skill = skills.get(args[1].toLowerCase(Locale.ROOT));
            combat.cast(player, skill);
            return true;
        }

        if (args[0].equalsIgnoreCase("mentor")) {
            if (!sender.hasPermission("therian.admin")) {
                sender.sendMessage(Component.text("Недостаточно прав."));
                return true;
            }
            if (!(sender instanceof Player player) || args.length != 3 || !args[1].equalsIgnoreCase("create")) {
                sender.sendMessage(Component.text("Использование: /therian mentor create <warrior|archer|assassin|mage|summoner>"));
                return true;
            }
            try {
                TrainingDiscipline discipline = TrainingDiscipline.valueOf(args[2].toUpperCase(Locale.ROOT));
                Villager villager = player.getWorld().spawn(player.getLocation(), Villager.class);
                mentors.markMentor(villager, discipline);
                player.sendMessage(Component.text("Создан наставник направления " + discipline.name()));
            } catch (IllegalArgumentException exception) {
                player.sendMessage(Component.text("Неизвестное направление."));
            }
            return true;
        }

        if (args[0].equalsIgnoreCase("scroll")) {
            if (!sender.hasPermission("therian.admin")) {
                sender.sendMessage(Component.text("Недостаточно прав."));
                return true;
            }
            if (args.length != 4 || !args[1].equalsIgnoreCase("give")) {
                sender.sendMessage(Component.text("Использование: /therian scroll give <player> <skill-id>"));
                return true;
            }
            Player target = Bukkit.getPlayerExact(args[2]);
            SkillDefinition skill = skills.get(args[3].toLowerCase(Locale.ROOT));
            if (target == null || skill == null || skill.source() != SkillSource.SCROLL) {
                sender.sendMessage(Component.text("Игрок не найден или для умения не предусмотрен свиток."));
                return true;
            }
            var leftovers = target.getInventory().addItem(scrolls.create(skill.id()));
            leftovers.values().forEach(item -> target.getWorld().dropItemNaturally(target.getLocation(), item));
            sender.sendMessage(Component.text("Свиток выдан игроку " + target.getName()));
            return true;
        }

        sender.sendMessage(Component.text("Неизвестная команда. Используйте /therian."));
        return true;
    }

    @Override
    public List<String> onTabComplete(CommandSender sender, Command command, String alias, String[] args) {
        if (args.length == 1) {
            return List.of("menu", "profile", "skills", "xp", "cast", "mentor", "scroll", "recovery").stream()
                    .filter(value -> value.startsWith(args[0].toLowerCase(Locale.ROOT)))
                    .filter(value -> !List.of("xp", "mentor", "scroll", "recovery").contains(value)
                            || sender.hasPermission("therian.admin"))
                    .toList();
        }
        if (args.length == 2 && args[0].equalsIgnoreCase("cast")) {
            return skills.all().stream().map(SkillDefinition::id)
                    .filter(value -> value.startsWith(args[1].toLowerCase(Locale.ROOT))).toList();
        }
        if (args.length == 2 && args[0].equalsIgnoreCase("mentor") && sender.hasPermission("therian.admin")) {
            return List.of("create").stream().filter(value -> value.startsWith(args[1].toLowerCase(Locale.ROOT))).toList();
        }
        if (args.length == 3 && args[0].equalsIgnoreCase("mentor") && args[1].equalsIgnoreCase("create")
                && sender.hasPermission("therian.admin")) {
            return java.util.Arrays.stream(TrainingDiscipline.values()).map(value -> value.name().toLowerCase(Locale.ROOT))
                    .filter(value -> value.startsWith(args[2].toLowerCase(Locale.ROOT))).toList();
        }
        if (args.length == 2 && args[0].equalsIgnoreCase("scroll") && sender.hasPermission("therian.admin")) {
            return List.of("give").stream().filter(value -> value.startsWith(args[1].toLowerCase(Locale.ROOT))).toList();
        }
        if (args.length == 3 && args[0].equalsIgnoreCase("scroll") && args[1].equalsIgnoreCase("give")
                && sender.hasPermission("therian.admin")) {
            return Bukkit.getOnlinePlayers().stream().map(Player::getName)
                    .filter(value -> value.toLowerCase(Locale.ROOT).startsWith(args[2].toLowerCase(Locale.ROOT))).toList();
        }
        if (args.length == 4 && args[0].equalsIgnoreCase("scroll") && args[1].equalsIgnoreCase("give")
                && sender.hasPermission("therian.admin")) {
            return skills.all().stream().filter(skill -> skill.source() == SkillSource.SCROLL)
                    .map(SkillDefinition::id)
                    .filter(value -> value.startsWith(args[3].toLowerCase(Locale.ROOT))).toList();
        }
        return List.of();
    }

    private void showProfile(Player player) {
        UUID id = player.getUniqueId();
        profiles.snapshot(id, player.getName()).whenComplete((profile, error) ->
                runForOnlinePlayer(id, online -> {
                    if (error != null) {
                        online.sendMessage(Component.text("Не удалось загрузить профиль. Сообщите администратору."));
                        logger.severe("Ошибка профиля " + id + ": " + rootMessage(error));
                        return;
                    }
                    sendProfile(online, profile);
                }));
    }

    private void grantExperience(UUID id, String name, long amount) {
        profiles.addExperience(id, name, amount).whenComplete((profile, error) ->
                runForOnlinePlayer(id, online -> {
                    if (error != null) {
                        online.sendMessage(Component.text("Не удалось начислить опыт."));
                        logger.severe("Ошибка начисления опыта " + id + ": " + rootMessage(error));
                        return;
                    }
                    online.sendMessage(Component.text("Начислено " + amount + " опыта."));
                    sendProfile(online, profile);
                }));
    }

    private void runForSender(CommandSender sender, Runnable action) {
        try {
            scheduler.runTask(plugin, action);
        } catch (RuntimeException exception) {
            logger.warning("Не удалось отправить ответ командующему: " + rootMessage(exception));
        }
    }

    private void runForOnlinePlayer(UUID id, java.util.function.Consumer<Player> action) {
        try {
            scheduler.runTask(plugin, () -> {
                Player online = Bukkit.getPlayer(id);
                if (online != null) action.accept(online);
            });
        } catch (RuntimeException exception) {
            logger.warning("Не удалось отправить ответ игроку " + id + ": " + rootMessage(exception));
        }
    }

    private void sendProfile(Player player, PlayerProfile profile) {
        player.sendMessage(Component.text("=== Профиль THERIAN ==="));
        player.sendMessage(Component.text(profile.playerName() + " | Уровень " + profile.level()));
        player.sendMessage(Component.text("Опыт: " + profile.experience() + " / "
                + profile.experienceRequiredForNextLevel()));
        player.sendMessage(Component.text("Сила: " + profile.strength() + " | Живучесть: " + profile.vitality()));
        player.sendMessage(Component.text("Ловкость: " + profile.agility() + " | Интеллект: " + profile.intelligence()));
        player.sendMessage(Component.text("Изучено умений: " + profile.learnedSkills().size()));
        player.sendMessage(Component.text("Мастерство оружия: " + profile.weaponMastery()));
    }

    private static String rootMessage(Throwable throwable) {
        Throwable current = throwable;
        while (current.getCause() != null) current = current.getCause();
        return current.getMessage() == null ? current.getClass().getSimpleName() : current.getMessage();
    }
}
