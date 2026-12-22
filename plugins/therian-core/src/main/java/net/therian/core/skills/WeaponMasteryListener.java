package net.therian.core.skills;

import net.therian.core.profile.PlayerProfile;
import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.NamespacedKey;
import org.bukkit.entity.Player;
import org.bukkit.entity.Projectile;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.entity.EntityDamageByEntityEvent;
import org.bukkit.event.entity.ProjectileLaunchEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.Plugin;
import org.bukkit.scheduler.BukkitScheduler;
import org.bukkit.scheduler.BukkitTask;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicLong;
import java.util.logging.Logger;

public final class WeaponMasteryListener implements Listener {
    private static final long GAIN_INTERVAL_MILLIS = 1000L;
    private static final long FLUSH_INTERVAL_TICKS = 100L;

    private final Plugin plugin;
    private final ProfileService profiles;
    private final NamespacedKey projectileFamilyKey;
    private final BukkitScheduler scheduler;
    private final Logger logger;
    private final Map<UUID, Map<String, Integer>> mastery = new HashMap<>();
    private final Map<UUID, Map<String, Integer>> pendingGains = new HashMap<>();
    private final Map<UUID, Integer> inFlightBatches = new HashMap<>();
    private final Map<UUID, String> playerNames = new HashMap<>();
    private final Map<String, Long> lastGain = new HashMap<>();
    private final Map<UUID, Long> sessions = new HashMap<>();
    private final AtomicLong sessionSequence = new AtomicLong();
    private final BukkitTask flushTask;

    public WeaponMasteryListener(Plugin plugin, ProfileService profiles) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.projectileFamilyKey = new NamespacedKey(plugin, "projectile_weapon_family");
        this.scheduler = plugin.getServer().getScheduler();
        this.logger = plugin.getLogger();
        this.flushTask = scheduler.runTaskTimer(plugin, this::flushAll, FLUSH_INTERVAL_TICKS,
                FLUSH_INTERVAL_TICKS);
    }

    @EventHandler
    public void onJoin(PlayerJoinEvent event) {
        Player player = event.getPlayer();
        UUID id = player.getUniqueId();
        long session = sessionSequence.incrementAndGet();
        sessions.put(id, session);
        playerNames.put(id, player.getName());
        profiles.snapshot(id, player.getName()).whenComplete((profile, error) -> runOnServer(() -> {
            if (!Long.valueOf(session).equals(sessions.get(id)) || Bukkit.getPlayer(id) == null) return;
            if (error != null) {
                logger.warning("Could not load weapon mastery for " + id + ": " + error.getMessage());
                return;
            }
            mastery.put(id, mergePending(profile, pendingGains.get(id)));
        }));
    }

    @EventHandler(ignoreCancelled = true)
    public void onProjectileLaunch(ProjectileLaunchEvent event) {
        if (!(event.getEntity().getShooter() instanceof Player player)) return;
        WeaponFamily family = WeaponFamily.from(player.getInventory().getItemInMainHand().getType());
        if (family == null) return;
        event.getEntity().getPersistentDataContainer().set(
                projectileFamilyKey, PersistentDataType.STRING, family.id());
    }

    @EventHandler(priority = EventPriority.HIGHEST, ignoreCancelled = true)
    public void onDamage(EntityDamageByEntityEvent event) {
        Player player;
        WeaponFamily family;
        if (event.getDamager() instanceof Player direct) {
            player = direct;
            family = WeaponFamily.from(player.getInventory().getItemInMainHand().getType());
        } else if (event.getDamager() instanceof Projectile projectile
                && projectile.getShooter() instanceof Player shooter) {
            player = shooter;
            String familyId = projectile.getPersistentDataContainer()
                    .get(projectileFamilyKey, PersistentDataType.STRING);
            family = familyFromId(familyId);
        } else {
            return;
        }

        if (family == null) return;
        UUID id = player.getUniqueId();
        if (!sessions.containsKey(id)) return;

        Map<String, Integer> values = mastery.computeIfAbsent(id, ignored -> new HashMap<>());
        int current = values.getOrDefault(family.id(), 0);
        event.setDamage(event.getDamage() * WeaponMasteryRules.damageMultiplier(current));

        if (!WeaponMasteryRules.canGain(current)) return;

        String throttleKey = id + ":" + family.id();
        long now = System.currentTimeMillis();
        if (now - lastGain.getOrDefault(throttleKey, 0L) < GAIN_INTERVAL_MILLIS) return;
        lastGain.put(throttleKey, now);

        values.put(family.id(), WeaponMasteryRules.masteryFromHit(current, 1));
        pendingGains.computeIfAbsent(id, ignored -> new HashMap<>())
                .merge(family.id(), 1, Math::addExact);
    }

    /** Called before ProfileListener's normal-priority quit handler queues unload. */
    @EventHandler(priority = EventPriority.LOWEST)
    public void onQuit(PlayerQuitEvent event) {
        UUID id = event.getPlayer().getUniqueId();
        boolean flushQueued = flushPlayer(id, event.getPlayer().getName());
        sessions.remove(id);
        mastery.remove(id);
        if (!flushQueued && !inFlightBatches.containsKey(id)) playerNames.remove(id);
        String prefix = id + ":";
        lastGain.keySet().removeIf(key -> key.startsWith(prefix));
    }

    /** Stops the timer and queues every remaining batch before ProfileService.close(). */
    public void stopAndFlush() {
        flushTask.cancel();
        flushAll();
    }

    private void flushAll() {
        for (var entry : new HashMap<>(pendingGains).entrySet()) {
            String name = playerNames.get(entry.getKey());
            if (name != null) flushPlayer(entry.getKey(), name);
        }
    }

    private boolean flushPlayer(UUID id, String playerName) {
        Map<String, Integer> batch = pendingGains.remove(id);
        if (batch == null || batch.isEmpty()) return false;
        long session = sessions.getOrDefault(id, -1L);
        inFlightBatches.merge(id, 1, Integer::sum);

        profiles.addWeaponMastery(id, playerName, batch).whenComplete((updated, error) -> {
            if (error != null) {
                runOnServer(() -> {
                    finishFlush(id);
                    Map<String, Integer> newer = pendingGains.remove(id);
                    if (newer != null) {
                        newer.forEach((weapon, amount) -> batch.merge(weapon, amount, Math::addExact));
                    }
                    pendingGains.put(id, batch);
                    logger.warning("Could not persist weapon mastery batch for " + id + ": " + error.getMessage());
                });
                return;
            }
            runOnServer(() -> {
                finishFlush(id);
                if (Long.valueOf(session).equals(sessions.get(id)) && Bukkit.getPlayer(id) != null) {
                    Map<String, Integer> current = mastery.computeIfAbsent(id, ignored -> new HashMap<>());
                    updated.weaponMastery().forEach((weapon, value) ->
                            current.merge(weapon, value, Math::max));
                } else if (shouldForgetPlayerName(sessions.containsKey(id),
                        pendingGains.containsKey(id), inFlightBatches.containsKey(id))) {
                    playerNames.remove(id);
                }
            });
        });
        return true;
    }


    static boolean shouldForgetPlayerName(boolean hasSession, boolean hasPending, boolean hasInFlight) {
        return !hasSession && !hasPending && !hasInFlight;
    }

    private void finishFlush(UUID id) {
        int remaining = inFlightBatches.getOrDefault(id, 1) - 1;
        if (remaining > 0) inFlightBatches.put(id, remaining);
        else inFlightBatches.remove(id);
    }

    private static Map<String, Integer> mergePending(
            PlayerProfile profile, Map<String, Integer> pending) {
        Map<String, Integer> result = new HashMap<>(profile.weaponMastery());
        if (pending != null) {
            pending.forEach((weapon, amount) -> result.put(weapon, (int) Math.min(100L,
                    (long) result.getOrDefault(weapon, 0) + amount)));
        }
        return result;
    }

    private void runOnServer(Runnable task) {
        try {
            scheduler.runTask(plugin, task);
        } catch (RuntimeException exception) {
            logger.warning("Could not schedule weapon mastery callback: " + exception.getMessage());
        }
    }

    private static WeaponFamily familyFromId(String id) {
        if (id == null) return null;
        for (WeaponFamily family : WeaponFamily.values()) {
            if (family.id().equals(id)) return family;
        }
        return null;
    }
}
