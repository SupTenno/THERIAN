package net.therian.core.skills;

import net.kyori.adventure.text.Component;
import net.therian.core.BukkitThreadGuard;
import net.therian.core.items.EquipmentService;
import net.therian.core.items.EquipmentService.CharacterStats;
import net.therian.core.profile.PlayerProfile;
import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.FluidCollisionMode;
import org.bukkit.entity.Entity;
import org.bukkit.entity.LivingEntity;
import org.bukkit.entity.Player;
import org.bukkit.entity.Wolf;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.entity.EntityDamageByEntityEvent;
import org.bukkit.event.entity.EntityDeathEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.plugin.Plugin;
import org.bukkit.scheduler.BukkitScheduler;
import org.bukkit.util.RayTraceResult;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import java.util.logging.Level;
import java.util.logging.Logger;

/** Executes the first server-side skill effects and owns per-player cooldowns. */
public final class SkillCombatService implements Listener {
    private static final long COOLDOWN_NANOS = 5_000_000_000L;
    private static final long SUMMON_DURATION_TICKS = 20L * 30L;
    private final Plugin plugin;
    private final ProfileService profiles;
    private final EquipmentService equipment;
    private final BukkitScheduler scheduler;
    private final Logger logger;
    private final Map<String, Long> cooldowns = new HashMap<>();
    private final SkillCastGate pendingCasts = new SkillCastGate();
    private final Map<UUID, Wolf> activeSummons = new HashMap<>();

    public SkillCombatService(Plugin plugin, ProfileService profiles, EquipmentService equipment) {
        if (plugin == null || profiles == null || equipment == null) {
            throw new IllegalArgumentException("Plugin, profile service and equipment service are required");
        }
        this.plugin = plugin;
        this.profiles = profiles;
        this.equipment = equipment;
        this.scheduler = plugin.getServer().getScheduler();
        this.logger = plugin.getLogger();
    }

    public void cast(Player player, SkillDefinition skill) {
        BukkitThreadGuard.requirePrimaryThread("SkillCombatService");
        if (player == null) throw new IllegalArgumentException("Player cannot be null");
        if (skill == null) {
            player.sendMessage(Component.text("Такого умения нет."));
            return;
        }
        String key = key(player.getUniqueId(), skill.id());
        long now = System.nanoTime();
        Long until = cooldowns.get(key);
        if (until != null && isCoolingDown(now, until)) {
            long remainingNanos = until - now;
            long remainingSeconds = (remainingNanos + 999_999_999L) / 1_000_000_000L;
            player.sendMessage(Component.text("Умение восстановится через " + remainingSeconds + " сек."));
            return;
        }

        UUID playerId = player.getUniqueId();
        Object requestToken = pendingCasts.begin(key);
        if (requestToken == null) return;

        profiles.snapshot(playerId, player.getName()).whenComplete((profile, error) -> {
            try {
                scheduler.runTask(plugin, () -> {
                    try {
                        Player online = Bukkit.getPlayer(playerId);
                        if (online == null || online != player) return;
                        if (error != null || profile == null || !profile.learnedSkills().contains(skill.id())) {
                            online.sendMessage(Component.text("Вы ещё не изучили это умение."));
                            if (error != null) {
                                logger.warning("Could not read profile before skill cast: " + error.getMessage());
                            }
                            return;
                        }
                        execute(online, skill, profile);
                    } finally {
                        pendingCasts.complete(key, requestToken);
                    }
                });
            } catch (RuntimeException exception) {
                pendingCasts.complete(key, requestToken);
                logger.warning("Could not schedule skill cast callback: " + exception.getMessage());
            }
        });
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent event) {
        UUID playerId = event.getPlayer().getUniqueId();
        String prefix = playerId + ":";
        cooldowns.keySet().removeIf(key -> key.startsWith(prefix));
        pendingCasts.removePlayer(playerId);
        removeSummon(playerId);
    }

    @EventHandler
    public void onSummonDeath(EntityDeathEvent event) {
        UUID deadEntityId = event.getEntity().getUniqueId();
        activeSummons.entrySet().removeIf(
                entry -> entry.getValue().getUniqueId().equals(deadEntityId));
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void onSkillDamageStart(EntityDamageByEntityEvent event) {
        if (!(event.getDamager() instanceof Player attacker)) return;
        UUID attackerId = attacker.getUniqueId();
        if (!SkillDamageContext.isActive(attackerId)) return;
        SkillDamageContext.observeDamageEvent(
                attackerId, event.getEntity().getUniqueId(), event);
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void onSkillDamageResult(EntityDamageByEntityEvent event) {
        if (!(event.getDamager() instanceof Player attacker)) return;
        UUID attackerId = attacker.getUniqueId();
        if (!SkillDamageContext.isActive(attackerId)) return;
        SkillDamageContext.recordDamageResult(
                attackerId,
                event.getEntity().getUniqueId(),
                event,
                !event.isCancelled() && event.getFinalDamage() > 0.0);
    }

    /** Removes temporary summons while the plugin is being disabled or reloaded. */
    public void close() {
        SkillBukkitThreadGuard.requirePrimaryThread(Bukkit.isPrimaryThread());
        for (UUID playerId : java.util.List.copyOf(activeSummons.keySet())) {
            removeSummon(playerId);
        }
        cooldowns.clear();
        pendingCasts.clear();
    }

    private void removeSummon(UUID playerId) {
        Wolf wolf = activeSummons.remove(playerId);
        if (wolf != null && wolf.isValid()) {
            wolf.remove();
        }
    }

    private void expireSummon(UUID playerId, Wolf wolf) {
        activeSummons.remove(playerId, wolf);
        if (wolf.isValid()) {
            wolf.remove();
        }
    }

    private void execute(Player player, SkillDefinition skill, PlayerProfile profile) {
        CharacterStats stats = equipment.effectiveStats(player, profile);
        long now = System.nanoTime();
        String key = key(player.getUniqueId(), skill.id());
        Long until = cooldowns.get(key);
        if (until != null && isCoolingDown(now, until)) return;

        if (skill.id().equals("therian:summoner/wolf_call")) {
            Wolf existing = activeSummons.get(player.getUniqueId());
            if (existing != null && existing.isValid()) {
                player.sendMessage(Component.text("Ваш духовный спутник уже рядом."));
                return;
            }
            activeSummons.remove(player.getUniqueId());

            UUID playerId = player.getUniqueId();
            Wolf wolf;
            try {
                wolf = TemporaryEntityLifecycle.spawnAndSchedule(
                        () -> player.getWorld().spawn(player.getLocation(), Wolf.class),
                        summonedWolf -> {
                            summonedWolf.setOwner(player);
                            // Temporary skill summons must not be written into world chunk data.
                            summonedWolf.setPersistent(false);
                            summonedWolf.customName(Component.text("Призванный волк"));
                            summonedWolf.setCustomNameVisible(true);
                            scheduler.runTaskLater(
                                    plugin,
                                    () -> expireSummon(playerId, summonedWolf),
                                    SUMMON_DURATION_TICKS);
                        },
                        summonedWolf -> {
                            if (summonedWolf.isValid()) {
                                summonedWolf.remove();
                            }
                        });
            } catch (RuntimeException exception) {
                logger.log(Level.WARNING, "Could not create or schedule temporary wolf summon cleanup", exception);
                player.sendMessage(Component.text("Не удалось призвать спутника. Попробуйте позже."));
                return;
            }

            activeSummons.put(playerId, wolf);
            cooldowns.put(key, now + COOLDOWN_NANOS);
            player.sendMessage(Component.text("Духовный спутник откликнулся на зов."));
            return;
        }

        RayTraceResult trace = player.getWorld().rayTrace(
                player.getEyeLocation(), player.getEyeLocation().getDirection(),
                20.0, FluidCollisionMode.NEVER, true, 0.6,
                BukkitCombatTargetPolicy::canBeSkillTarget);
        Entity hit = trace == null ? null : trace.getHitEntity();
        if (!(hit instanceof LivingEntity target) || !BukkitCombatTargetPolicy.canBeSkillTarget(target)) {
            player.sendMessage(Component.text("Нет цели перед вами."));
            return;
        }

        double damage = switch (skill.id()) {
            case "therian:warrior/power_strike" -> 6.0 + stats.strength() * 0.15;
            case "therian:archer/aimed_shot" -> 7.0 + stats.agility() * 0.12;
            case "therian:assassin/quick_cut" -> 5.0 + stats.agility() * 0.18;
            case "therian:mage/arcane_bolt" -> 6.0 + stats.intelligence() * 0.16;
            default -> 0.0;
        };
        if (damage <= 0) {
            player.sendMessage(Component.text("Для этого умения пока не настроен боевой эффект."));
            return;
        }
        boolean damageApplied;
        try (SkillDamageContext.Scope context = SkillDamageContext.begin(
                player.getUniqueId(), target.getUniqueId())) {
            target.damage(damage, player);
            damageApplied = context.wasDamageApplied();
        }
        if (!damageApplied) {
            player.sendMessage(Component.text("Цель защищена или не получила урон."));
            return;
        }

        cooldowns.put(key, System.nanoTime() + COOLDOWN_NANOS);
        player.sendMessage(Component.text("Вы применили " + skill.id() + "."));
    }

    static boolean isCoolingDown(long now, long cooldownUntil) {
        // Subtraction preserves monotonic ordering across System.nanoTime() wraparound.
        return now - cooldownUntil < 0;
    }

    private static String key(UUID playerId, String skillId) {
        return playerId + ":" + skillId;
    }
}
