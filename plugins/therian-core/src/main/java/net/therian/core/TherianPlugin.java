package net.therian.core;

import net.kyori.adventure.text.Component;
import net.therian.core.profile.PlayerProfile;
import net.therian.core.profile.ProfileService;
import net.therian.core.profile.ProfileStorage;
import net.therian.core.skills.*;
import org.bukkit.Bukkit;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.entity.Villager;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.plugin.java.JavaPlugin;

import java.util.UUID;
import java.util.concurrent.CompletionException;

public final class TherianPlugin extends JavaPlugin implements Listener {
    private ProfileService profiles;
    private SkillRegistry skills;
    private SkillScrollFactory scrolls;
    private MentorListener mentors;
    private SkillCombatService combat;

    @Override
    public void onEnable() {
        profiles = new ProfileService(new ProfileStorage(getDataFolder().toPath().resolve("players")));
        skills = new SkillRegistry();
        scrolls = new SkillScrollFactory(this);
        mentors = new MentorListener(this, profiles, skills);
        combat = new SkillCombatService(this, profiles);
        getServer().getPluginManager().registerEvents(this, this);
        getServer().getPluginManager().registerEvents(mentors, this);
        getServer().getPluginManager().registerEvents(new SkillScrollListener(this, profiles, skills, scrolls), this);
        getServer().getPluginManager().registerEvents(new WeaponMasteryListener(this, profiles), this);
        getLogger().info("THERIAN Core " + getPluginMeta().getVersion() + " загружен.");
    }

    @Override
    public void onDisable() {
        if (profiles != null) profiles.close();
        getLogger().info("THERIAN Core остановлен.");
    }

    @EventHandler
    public void onPlayerJoin(PlayerJoinEvent event) {
        UUID id = event.getPlayer().getUniqueId();
        profiles.load(id, event.getPlayer().getName()).whenComplete((profile, error) -> {
            if (error != null) getLogger().severe("Не удалось загрузить профиль " + id + ": " + rootMessage(error));
        });
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        if (!command.getName().equalsIgnoreCase("therian")) return false;
        if (args.length == 0) {
            sender.sendMessage(Component.text("THERIAN Core " + getPluginMeta().getVersion() + " — Paper 1.21.11"));
            sender.sendMessage(Component.text("/therian profile | cast <skill-id> | mentor create <discipline> | scroll give <player> <skill-id>"));
            return true;
        }

        if (args[0].equalsIgnoreCase("profile")) {
            if (!(sender instanceof Player player)) {
                sender.sendMessage(Component.text("Эта команда доступна только игроку."));
                return true;
            }
            showProfile(player);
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

        if (args[0].equalsIgnoreCase("cast")) {
            if (!(sender instanceof Player player) || args.length != 2) {
                sender.sendMessage(Component.text("Использование: /therian cast <skill-id>"));
                return true;
            }
            SkillDefinition skill = skills.get(args[1].toLowerCase(java.util.Locale.ROOT));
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
                TrainingDiscipline discipline = TrainingDiscipline.valueOf(args[2].toUpperCase(java.util.Locale.ROOT));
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
            SkillDefinition skill = skills.get(args[3].toLowerCase(java.util.Locale.ROOT));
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

    private void showProfile(Player player) {
        UUID id = player.getUniqueId();
        profiles.snapshot(id, player.getName()).whenComplete((profile, error) ->
                getServer().getScheduler().runTask(this, () -> {
                    Player online = Bukkit.getPlayer(id);
                    if (online == null) return;
                    if (error != null) {
                        online.sendMessage(Component.text("Не удалось загрузить профиль."));
                        getLogger().severe("Ошибка профиля " + id + ": " + rootMessage(error));
                        return;
                    }
                    sendProfile(online, profile);
                }));
    }

    private void grantExperience(UUID id, String name, long amount) {
        profiles.addExperience(id, name, amount).whenComplete((profile, error) ->
                getServer().getScheduler().runTask(this, () -> {
                    Player online = Bukkit.getPlayer(id);
                    if (online == null) return;
                    if (error != null) {
                        online.sendMessage(Component.text("Не удалось начислить опыт."));
                        getLogger().severe("Ошибка начисления опыта " + id + ": " + rootMessage(error));
                        return;
                    }
                    online.sendMessage(Component.text("Начислено " + amount + " опыта."));
                    sendProfile(online, profile);
                }));
    }

    private void sendProfile(Player player, PlayerProfile profile) {
        player.sendMessage(Component.text("=== Профиль THERIAN ==="));
        player.sendMessage(Component.text(profile.playerName() + " | Уровень " + profile.level()));
        player.sendMessage(Component.text("Опыт: " + profile.experience() + " / " + profile.experienceRequiredForNextLevel()));
        player.sendMessage(Component.text("Сила: " + profile.strength() + " | Живучесть: " + profile.vitality()));
        player.sendMessage(Component.text("Ловкость: " + profile.agility() + " | Интеллект: " + profile.intelligence()));
        player.sendMessage(Component.text("Изучено умений: " + profile.learnedSkills().size()));
        player.sendMessage(Component.text("Мастерство оружия: " + profile.weaponMastery()));
    }

    private static String rootMessage(Throwable throwable) {
        Throwable current = throwable;
        while (current.getCause() != null && (current instanceof CompletionException || current.getCause() != null))
            current = current.getCause();
        return current.getMessage() == null ? current.getClass().getSimpleName() : current.getMessage();
    }
}
