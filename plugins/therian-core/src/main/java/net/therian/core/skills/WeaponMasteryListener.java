package net.therian.core.skills;

import net.therian.core.profile.ProfileService;
import com.destroystokyo.paper.event.player.PlayerLaunchProjectileEvent;
import org.bukkit.Bukkit;
import org.bukkit.NamespacedKey;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Player;
import org.bukkit.inventory.ItemStack;
import org.bukkit.entity.Projectile;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.entity.EntityDamageByEntityEvent;
import org.bukkit.event.entity.EntityShootBowEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.Plugin;
import org.bukkit.scheduler.BukkitScheduler;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CompletionException;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.atomic.AtomicLong;
import java.util.logging.Level;
import java.util.logging.Logger;

public final class WeaponMasteryListener implements Listener {
    private static final long MASTERY_GAIN_COOLDOWN_NANOS = 1_000_000_000L;

    private final Plugin plugin;
    private final ProfileService profiles;
    private final NamespacedKey projectileFamilyKey;
    private final NamespacedKey itemFamilyKey;
    private final BukkitScheduler scheduler;
    private final Logger logger;
    private final Map<UUID, Map<String, Integer>> mastery = new HashMap<>();
    private final MasteryAwardGate awardGate = new MasteryAwardGate();
    private final Map<UUID, Long> sessions = new HashMap<>();
    private final AtomicLong sessionSequence = new AtomicLong();

    public WeaponMasteryListener(Plugin plugin, ProfileService profiles) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.projectileFamilyKey = new NamespacedKey(plugin, "projectile_weapon_family");
        this.itemFamilyKey = new NamespacedKey(plugin, "weapon_family");
        this.scheduler = plugin.getServer().getScheduler();
        this.logger = plugin.getLogger();
    }

    @EventHandler
    public void onJoin(PlayerJoinEvent event) {
        load(event.getPlayer());
    }

    /**
     * Initializes mastery state for a player who was already online when the plugin enabled.
     */
    public void load(Player player) {
        UUID id = player.getUniqueId();
        long session = sessionSequence.incrementAndGet();
        sessions.put(id, session);
        // A refreshed session must not use mastery cached by an older session
        // while its own persisted snapshot is still loading.
        mastery.remove(id);
        awardGate.clearPrefix(id + ":");
        profiles.snapshot(id, player.getName()).whenComplete((profile, error) -> {
            if (error != null) {
                logger.log(Level.WARNING, "Could not load weapon mastery for " + id, unwrap(error));
            }
            runOnServer(() -> {
                if (!Long.valueOf(session).equals(sessions.get(id)) || Bukkit.getPlayer(id) == null) return;
                if (error != null) return;
                if (profile == null) {
                    logger.warning("Could not load weapon mastery for " + id + ": profile snapshot was empty");
                    return;
                }
                mastery.put(id, profile.weaponMastery());
            });
        });
    }

    @EventHandler(ignoreCancelled = true)
    public void onPlayerLaunchProjectile(PlayerLaunchProjectileEvent event) {
        WeaponFamily family = resolveFamily(event.getItemStack());
        markProjectileFamily(event.getProjectile(), family);
    }

    @EventHandler(ignoreCancelled = true)
    public void onBowShoot(EntityShootBowEvent event) {
        if (!(event.getEntity() instanceof Player)) return;
        if (!(event.getProjectile() instanceof Projectile projectile)) return;
        WeaponFamily family = resolveFamily(event.getBow());
        markProjectileFamily(projectile, family);
    }

    private void markProjectileFamily(Projectile projectile, WeaponFamily family) {
        if (family == null) return;
        projectile.getPersistentDataContainer().set(
                projectileFamilyKey, PersistentDataType.STRING, family.id());
    }

    @EventHandler(priority = EventPriority.HIGHEST, ignoreCancelled = true)
    public void onDamage(EntityDamageByEntityEvent event) {
        WeaponHit hit = resolveHit(event);
        if (hit == null) return;

        UUID id = hit.player().getUniqueId();
        // Do not apply bonuses until this connection's profile snapshot is ready.
        if (!sessions.containsKey(id) || !mastery.containsKey(id)) return;
        Map<String, Integer> values = mastery.get(id);
        int current = values == null ? 0 : values.getOrDefault(hit.family().id(), 0);
        double damage = event.getDamage();
        if (!Double.isFinite(damage) || damage <= 0.0) return;
        event.setDamage(WeaponMasteryRules.scaleDamage(damage, current));
    }

    /**
     * Award progress only after all ordinary damage handlers have had a chance
     * to cancel the hit or reduce its final damage to zero.
     */
    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onDamageConfirmed(EntityDamageByEntityEvent event) {
        if (!WeaponMasteryRules.isSuccessfulHit(event.isCancelled(), event.getFinalDamage())) return;
        WeaponHit hit = resolveHit(event);
        if (hit == null) return;

        UUID id = hit.player().getUniqueId();
        if (!sessions.containsKey(id) || !mastery.containsKey(id)) return;
        long session = sessions.get(id);

        String throttleKey = id + ":" + hit.family().id();
        if (!awardGate.tryBegin(
                throttleKey, session, System.nanoTime(), MASTERY_GAIN_COOLDOWN_NANOS)) return;

        profiles.addWeaponMastery(id, hit.player().getName(), hit.family().id(), 1)
                .whenComplete((updated, error) -> {
                    if (error != null) {
                        logger.log(Level.WARNING, "Could not save weapon mastery for " + id, unwrap(error));
                    }
                    runOnServer(() -> {
                        // Release/confirm the reservation before checking the connection:
                        // a failed write must be retryable, while a stale session must
                        // never alter a reservation owned by a newer connection.
                        awardGate.complete(
                                throttleKey, session, System.nanoTime(), error == null && updated != null);
                        if (error != null) return;
                        if (updated == null) {
                            logger.warning("Could not save weapon mastery for " + id + ": update result was empty");
                            return;
                        }
                        if (!Long.valueOf(session).equals(sessions.get(id)) || Bukkit.getPlayer(id) == null) return;
                        mastery.put(id, updated.weaponMastery());
                    });
                });
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent event) {
        UUID id = event.getPlayer().getUniqueId();
        sessions.remove(id);
        mastery.remove(id);
        awardGate.clearPrefix(id + ":");
    }

    private WeaponHit resolveHit(EntityDamageByEntityEvent event) {
        // Prefer Paper's explicit damage source. Its direct entity identifies the
        // weapon/projectile, while its causing entity identifies the responsible player.
        Entity directEntity = event.getDamageSource().getDirectEntity();
        if (directEntity == null) directEntity = event.getDamager();
        Entity causingEntity = event.getDamageSource().getCausingEntity();

        if (directEntity instanceof Player direct) {
            // A direct player hit is valid only if Paper does not attribute it to
            // a different (or non-player) causing entity.
            UUID causingPlayerId = causingEntity instanceof Player causingPlayer
                    ? causingPlayer.getUniqueId() : null;
            if (!WeaponMasteryRules.isConsistentPlayerAttribution(
                    direct.getUniqueId(), causingEntity != null, causingPlayerId)) return null;

            // Skill effects call LivingEntity#damage(amount, player), which exposes
            // the player as the direct and causing entity too.
            if (direct.hasMetadata(SkillCombatService.SKILL_DAMAGE_METADATA)) return null;
            if (!WeaponMasteryRules.canEarnMastery(direct.getGameMode())) return null;
            WeaponFamily family = resolveFamily(direct.getInventory().getItemInMainHand());
            return family == null ? null : new WeaponHit(direct, family);
        }
        if (directEntity instanceof Projectile projectile) {
            var projectileSource = projectile.getShooter();
            Player projectileShooter = projectileSource instanceof Player player ? player : null;
            Player causingPlayer = causingEntity instanceof Player player ? player : null;
            if (!WeaponMasteryRules.isConsistentProjectileAttribution(
                    projectileShooter == null ? null : projectileShooter.getUniqueId(),
                    projectileSource != null,
                    causingEntity != null,
                    causingPlayer == null ? null : causingPlayer.getUniqueId())) return null;

            // Prefer the projectile's recorded owner. Fall back to Paper's
            // causing player only when the projectile has no owner at all.
            Player shooter = projectileShooter == null ? causingPlayer : projectileShooter;
            if (shooter == null || !WeaponMasteryRules.canEarnMastery(shooter.getGameMode())) return null;
            String familyId = projectile.getPersistentDataContainer()
                    .get(projectileFamilyKey, PersistentDataType.STRING);
            WeaponFamily family = familyFromId(familyId);
            return family == null ? null : new WeaponHit(shooter, family);
        }
        return null;
    }

    private void runOnServer(Runnable task) {
        try {
            scheduler.runTask(plugin, task);
        } catch (RuntimeException exception) {
            logger.log(Level.WARNING, "Could not schedule weapon mastery callback", exception);
        }
    }

    private static Throwable unwrap(Throwable error) {
        Throwable current = error;
        while ((current instanceof CompletionException || current instanceof ExecutionException)
                && current.getCause() != null) {
            current = current.getCause();
        }
        return current;
    }

    /**
     * Resolves custom weapon families before falling back to vanilla material types.
     * Custom item creators must store a WeaponFamily.id() string under therian:weapon_family.
     */
    private WeaponFamily resolveFamily(ItemStack item) {
        if (item == null || item.getType().isAir()) return null;
        String familyId = item.getPersistentDataContainer()
                .get(itemFamilyKey, PersistentDataType.STRING);
        return WeaponFamily.resolve(item.getType(), familyId);
    }

    private static WeaponFamily familyFromId(String id) {
        return WeaponFamily.fromId(id);
    }

    private record WeaponHit(Player player, WeaponFamily family) {}
}
