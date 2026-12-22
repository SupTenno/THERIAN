package net.therian.core.skills;

import net.kyori.adventure.text.Component;
import net.therian.core.profile.PlayerProfile;
import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.entity.Entity;
import org.bukkit.entity.LivingEntity;
import org.bukkit.entity.Player;
import org.bukkit.entity.Wolf;
import org.bukkit.plugin.Plugin;
import org.bukkit.util.RayTraceResult;

import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

public final class SkillCombatService {
    private final Plugin plugin;
    private final ProfileService profiles;
    private final Map<String, Long> cooldowns = new ConcurrentHashMap<>();

    public SkillCombatService(Plugin plugin, ProfileService profiles) {
        this.plugin = plugin; this.profiles = profiles;
    }

    public void cast(Player player, SkillDefinition skill) {
        if (skill == null) { player.sendMessage(Component.text("Такого умения нет.")); return; }
        String key = player.getUniqueId() + ":" + skill.id();
        long now = System.currentTimeMillis();
        long until = cooldowns.getOrDefault(key, 0L);
        if (until > now) {
            player.sendMessage(Component.text("Умение восстановится через " + ((until - now + 999) / 1000) + " сек."));
            return;
        }
        profiles.snapshot(player.getUniqueId(), player.getName()).whenComplete((profile, error) ->
                Bukkit.getScheduler().runTask(plugin, () -> {
                    if (!player.isOnline()) return;
                    if (error != null || !profile.learnedSkills().contains(skill.id())) {
                        player.sendMessage(Component.text("Вы ещё не изучили это умение."));
                        return;
                    }
                    execute(player, skill, profile);
                }));
    }

    private void execute(Player player, SkillDefinition skill, PlayerProfile profile) {
        long now = System.currentTimeMillis();
        String key = player.getUniqueId() + ":" + skill.id();
        if (cooldowns.getOrDefault(key, 0L) > now) return;
        cooldowns.put(key, now + 5000L);

        if (skill.id().equals("therian:summoner/wolf_call")) {
            Wolf wolf = player.getWorld().spawn(player.getLocation(), Wolf.class);
            wolf.setOwner(player);
            wolf.customName(Component.text("Призванный волк"));
            wolf.setCustomNameVisible(true);
            player.sendMessage(Component.text("Духовный спутник откликнулся на зов."));
            Bukkit.getScheduler().runTaskLater(plugin, () -> {
                if (wolf.isValid()) wolf.remove();
            }, 20L * 30L);
            return;
        }

        RayTraceResult trace = player.getWorld().rayTraceEntities(
                player.getEyeLocation(), player.getEyeLocation().getDirection(),
                20.0, 0.6, entity -> entity instanceof LivingEntity && entity != player);
        Entity hit = trace == null ? null : trace.getHitEntity();
        if (!(hit instanceof LivingEntity target)) {
            player.sendMessage(Component.text("Нет цели перед вами."));
            return;
        }

        double damage = switch (skill.id()) {
            case "therian:warrior/power_strike" -> 6.0 + profile.strength() * 0.15;
            case "therian:archer/aimed_shot" -> 7.0 + profile.agility() * 0.12;
            case "therian:assassin/quick_cut" -> 5.0 + profile.agility() * 0.18;
            case "therian:mage/arcane_bolt" -> 6.0 + profile.intelligence() * 0.16;
            default -> 0.0;
        };
        if (damage <= 0) {
            player.sendMessage(Component.text("Для этого умения пока не настроен боевой эффект."));
            return;
        }
        target.damage(damage, player);
        player.sendMessage(Component.text("Вы применили " + skill.id() + "."));
    }
}
