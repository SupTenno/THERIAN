package net.therian.core.skills;

import net.kyori.adventure.text.Component;
import net.therian.core.profile.PlayerProfile;
import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.entity.Entity;
import org.bukkit.FluidCollisionMode;
import org.bukkit.NamespacedKey;
import org.bukkit.entity.Monster;
import org.bukkit.entity.LivingEntity;
import org.bukkit.entity.Player;
import org.bukkit.entity.Tameable;
import org.bukkit.entity.Wolf;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.EventPriority;
import org.bukkit.event.entity.EntityDamageByEntityEvent;
import org.bukkit.event.entity.EntityDeathEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.event.player.PlayerChangedWorldEvent;
import org.bukkit.event.entity.PlayerDeathEvent;
import org.bukkit.plugin.Plugin;
import org.bukkit.scheduler.BukkitScheduler;
import org.bukkit.util.RayTraceResult;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.metadata.FixedMetadataValue;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.ConcurrentHashMap;
import java.util.logging.Logger;

/** Executes the first server-side skill effects and owns per-player cooldowns. */
public final class SkillCombatService implements Listener {
    static final String SKILL_DAMAGE_METADATA = "therian_skill_damage";
    private static final long COOLDOWN_NANOS = TimeUnit.SECONDS.toNanos(5);
    private final Plugin plugin;
    private final ProfileService profiles;
    private final BukkitScheduler scheduler;
    private final Logger logger;
    private final SkillCooldowns cooldowns = new SkillCooldowns();
    private final NamespacedKey protectedEntityKey;
    private DamageAttempt activeDamageAttempt;
    private final SummonRegistry<Wolf> summonedWolves = new SummonRegistry<>();
    private final Map<UUID, Player> pendingCasts = new ConcurrentHashMap<>();

    public SkillCombatService(Plugin plugin, ProfileService profiles) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.scheduler = plugin.getServer().getScheduler();
        this.logger = plugin.getLogger();
        this.protectedEntityKey = new NamespacedKey(plugin, "protected");
    }

    public void cast(Player player, SkillDefinition skill) {
        if (skill == null) {
            player.sendMessage(Component.text("Такого умения нет."));
            return;
        }
        String key = key(player.getUniqueId(), skill.id());
        long remaining = cooldowns.remainingNanos(key);
        if (remaining > 0L) {
            long seconds = (remaining + 999_999_999L) / 1_000_000_000L;
            player.sendMessage(Component.text("Умение восстановится через " + seconds + " сек."));
            return;
        }

        UUID playerId = player.getUniqueId();
        if (pendingCasts.putIfAbsent(playerId, player) != null) {
            player.sendMessage(Component.text("Предыдущее применение умения ещё обрабатывается."));
            return;
        }
        profiles.snapshot(playerId, player.getName()).whenComplete((profile, error) -> {
            try {
                scheduler.runTask(plugin, () -> {
                    try {
                        Player online = Bukkit.getPlayer(playerId);
                        if (online == null || online != player) return;
                        if (error != null || profile == null) {
                            online.sendMessage(Component.text("Не удалось проверить профиль. Попробуйте позже."));
                            logger.warning("Could not read profile before skill cast: "
                                    + (error == null ? "empty profile" : error.getMessage()));
                            return;
                        }
                        if (!profile.learnedSkills().contains(skill.id())) {
                            online.sendMessage(Component.text("Вы ещё не изучили это умение."));
                            return;
                        }
                        execute(online, skill, profile);
                    } finally {
                        pendingCasts.remove(playerId, player);
                    }
                });
            } catch (RuntimeException exception) {
                pendingCasts.remove(playerId, player);
                logger.warning("Could not schedule skill cast callback: " + exception.getMessage());
            }
        });
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = false)
    public void onSkillDamageResolution(EntityDamageByEntityEvent event) {
        DamageAttempt attempt = activeDamageAttempt;
        if (attempt == null || event.getDamager() != attempt.attacker
                || event.getEntity() != attempt.target) return;

        attempt.resolution.observe(event.isCancelled(), event.getFinalDamage());
    }

    @EventHandler
    public void onSummonedWolfDeath(EntityDeathEvent event) {
        if (!(event.getEntity() instanceof Wolf wolf)) return;
        // Remove only the exact entity tracked as a summoned companion.
        summonedWolves.removeEntity(wolf);
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent event) {
        UUID playerId = event.getPlayer().getUniqueId();
        cooldowns.clearPrefix(playerId + ":");
        pendingCasts.remove(playerId, event.getPlayer());
        removeSummon(playerId);
    }

    @EventHandler
    public void onOwnerDeath(PlayerDeathEvent event) {
        removeSummon(event.getEntity().getUniqueId());
    }

    @EventHandler
    public void onOwnerWorldChange(PlayerChangedWorldEvent event) {
        removeSummon(event.getPlayer().getUniqueId());
    }

    /**
     * Removes transient combat entities before the plugin is disabled.
     * Bukkit cancels delayed tasks on disable, so relying on the 30-second
     * task alone could otherwise leave a summoned wolf saved in the world.
     */
    public void shutdown() {
        try {
            for (Wolf wolf : summonedWolves.all()) {
                try {
                    if (wolf.isValid()) wolf.remove();
                } catch (RuntimeException exception) {
                    logger.log(java.util.logging.Level.WARNING,
                            "Could not remove summoned wolf during combat shutdown.", exception);
                }
            }
        } finally {
            summonedWolves.clear();
            cooldowns.clear();
            pendingCasts.clear();
        }
    }

    private void execute(Player player, SkillDefinition skill, PlayerProfile profile) {
        String key = key(player.getUniqueId(), skill.id());
        if (cooldowns.remainingNanos(key) > 0L) return;

        if (skill.id().equals("therian:summoner/wolf_call")) {
            UUID playerId = player.getUniqueId();
            Wolf wolf = player.getWorld().spawn(player.getLocation(), Wolf.class);
            try {
                wolf.setOwner(player);
                wolf.setPersistent(false);
                wolf.customName(Component.text("Призванный волк"));
                wolf.setCustomNameVisible(true);
            } catch (RuntimeException exception) {
                if (wolf.isValid()) wolf.remove();
                throw exception;
            }

            Wolf previous = summonedWolves.replace(playerId, wolf);
            if (previous != null && previous.isValid()) previous.remove();
            cooldowns.start(key, COOLDOWN_NANOS);
            player.sendMessage(Component.text("Духовный спутник откликнулся на зов."));
            Bukkit.getScheduler().runTaskLater(plugin, () -> {
                if (summonedWolves.get(playerId) != wolf) return;
                summonedWolves.remove(playerId);
                if (wolf.isValid()) wolf.remove();
            }, 20L * 30L);
            return;
        }

        // Trace blocks and entities together so a target behind a wall cannot be hit.
        // Passable blocks (grass, signs, etc.) do not obstruct the skill ray.
        RayTraceResult trace = player.getWorld().rayTrace(
                player.getEyeLocation(), player.getEyeLocation().getDirection(),
                20.0, FluidCollisionMode.NEVER, true, 0.6,
                entity -> entity instanceof LivingEntity && entity != player);
        Entity hit = trace == null ? null : trace.getHitEntity();
        if (!(hit instanceof LivingEntity target)) {
            player.sendMessage(Component.text("Нет цели перед вами."));
            return;
        }
        if (!isAllowedTarget(target)) {
            player.sendMessage(Component.text("Это существо нельзя атаковать данным умением."));
            return;
        }

        double damage = switch (skill.id()) {
            case "therian:warrior/power_strike" -> 6.0 + profile.strength() * 0.15;
            case "therian:archer/aimed_shot" -> 7.0 + profile.agility() * 0.12;
            case "therian:assassin/quick_cut" -> 5.0 + profile.agility() * 0.18;
            case "therian:mage/arcane_bolt" -> 6.0 + profile.intelligence() * 0.16;
            default -> 0.0;
        };
        if (!Double.isFinite(damage) || damage <= 0) {
            player.sendMessage(Component.text("Для этого умения пока не настроен боевой эффект."));
            return;
        }
        DamageAttempt previousAttempt = activeDamageAttempt;
        DamageAttempt attempt = new DamageAttempt(player, target);
        activeDamageAttempt = attempt;
        try {
            // The damage event reports the player as its damager. Mark this
            // synchronous call so weapon mastery does not treat a skill as a
            // normal weapon strike or award weapon progression for it.
            player.setMetadata(SKILL_DAMAGE_METADATA, new FixedMetadataValue(plugin, true));
            target.damage(damage, player);
        } finally {
            player.removeMetadata(SKILL_DAMAGE_METADATA, plugin);
            activeDamageAttempt = previousAttempt;
        }
        if (!attempt.resolution.accepted()) {
            player.sendMessage(Component.text("Цель защищена или урон не может быть нанесён."));
            return;
        }

        cooldowns.start(key, COOLDOWN_NANOS);
        player.sendMessage(Component.text("Вы применили " + skill.id() + "."));
    }

    private void removeSummon(UUID playerId) {
        Wolf wolf = summonedWolves.remove(playerId);
        if (wolf != null && wolf.isValid()) {
            wolf.remove();
        }
    }

    private boolean isAllowedTarget(LivingEntity entity) {
        boolean protectedEntity = entity.isInvulnerable()
                || entity.getPersistentDataContainer().has(protectedEntityKey, PersistentDataType.BYTE);
        boolean tamed = entity instanceof Tameable tameable && tameable.isTamed();
        SkillTargetPolicy.TargetKind kind = SkillTargetPolicy.classify(
                entity instanceof Player,
                entity.hasMetadata("NPC"),
                protectedEntity,
                tamed,
                entity instanceof Monster
        );
        return SkillTargetPolicy.canTarget(kind);
    }

    private static final class DamageAttempt {
        private final Player attacker;
        private final LivingEntity target;
        private final SkillDamageResolution resolution = new SkillDamageResolution();

        private DamageAttempt(Player attacker, LivingEntity target) {
            this.attacker = attacker;
            this.target = target;
        }
    }

    private static String key(UUID playerId, String skillId) {
        return playerId + ":" + skillId;
    }
}
