package net.therian.core.skills;

import com.destroystokyo.paper.event.player.PlayerLaunchProjectileEvent;
import net.therian.core.items.ItemIdentityService;
import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.NamespacedKey;
import org.bukkit.entity.Player;
import org.bukkit.entity.Projectile;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.entity.EntityDamageByEntityEvent;
import org.bukkit.event.entity.EntityShootBowEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.plugin.Plugin;
import org.bukkit.scheduler.BukkitScheduler;

import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicLong;
import java.util.logging.Level;
import java.util.logging.Logger;

public final class WeaponMasteryListener implements Listener {
    private final Plugin plugin;
    private final ProfileService profiles;
    private final ItemIdentityService itemIdentity;
    private final NamespacedKey projectileFamilyKey;
    private final BukkitScheduler scheduler;
    private final Logger logger;
    private final Map<UUID, Map<String, Integer>> mastery = new HashMap<>();
    private final Map<String, Long> lastGain = new HashMap<>();
    private final Map<UUID, Long> sessions = new HashMap<>();
    private final AtomicLong sessionSequence = new AtomicLong();
    private final Map<EntityDamageByEntityEvent, PendingHit> pendingHits = new IdentityHashMap<>();

    /** Compatibility constructor for vanilla weapon mastery integrations. */
    public WeaponMasteryListener(Plugin plugin, ProfileService profiles) {
        this(plugin, profiles, null);
    }

    public WeaponMasteryListener(
            Plugin plugin, ProfileService profiles, ItemIdentityService itemIdentity) {
        if (plugin == null || profiles == null) {
            throw new IllegalArgumentException("Plugin and profile service are required");
        }
        this.plugin = plugin;
        this.profiles = profiles;
        this.itemIdentity = itemIdentity;
        this.projectileFamilyKey = new NamespacedKey(plugin, "projectile_weapon_family");
        this.scheduler = plugin.getServer().getScheduler();
        this.logger = plugin.getLogger();
    }

    @EventHandler
    public void onJoin(PlayerJoinEvent event) {
        Player player = event.getPlayer();
        UUID id = player.getUniqueId();
        long session = sessionSequence.incrementAndGet();
        sessions.put(id, session);
        profiles.snapshot(id, player.getName()).whenComplete((profile, error) -> {
            if (error != null) {
                logger.log(Level.WARNING, "Could not load weapon mastery for " + id, error);
            }
            runOnServer(() -> {
                if (!Long.valueOf(session).equals(sessions.get(id)) || Bukkit.getPlayer(id) == null) return;
                if (error != null || profile == null) return;
                mastery.put(id, profile.weaponMastery());
            });
        });
    }

    @EventHandler(ignoreCancelled = true)
    public void onBowShoot(EntityShootBowEvent event) {
        if (!(event.getEntity() instanceof Player player)
                || !(event.getProjectile() instanceof Projectile projectile)) return;
        ItemStack handItem = event.getHand() == EquipmentSlot.OFF_HAND
                ? player.getInventory().getItemInOffHand()
                : player.getInventory().getItemInMainHand();
        markProjectileFamily(projectile, resolveBowItem(event.getBow(), handItem));
    }

    static ItemStack resolveBowItem(ItemStack eventBow, ItemStack handFallback) {
        if (eventBow != null && !eventBow.getType().isAir()) {
            return eventBow;
        }
        return handFallback == null || handFallback.getType().isAir() ? null : handFallback;
    }

    @EventHandler(ignoreCancelled = true)
    public void onPlayerLaunch(PlayerLaunchProjectileEvent event) {
        markProjectileFamily(event.getProjectile(), event.getItemStack());
    }

    private void markProjectileFamily(Projectile projectile, ItemStack weapon) {
        WeaponFamily family = familyFor(weapon);
        if (family == null) return;
        projectile.getPersistentDataContainer().set(
                projectileFamilyKey, PersistentDataType.STRING, family.id());
    }

    @EventHandler(priority = EventPriority.HIGHEST, ignoreCancelled = true)
    public void onDamage(EntityDamageByEntityEvent event) {
        Player player;
        WeaponFamily family;
        if (event.getDamager() instanceof Player direct) {
            player = direct;
            family = familyFor(player.getInventory().getItemInMainHand());
        } else if (event.getDamager() instanceof Projectile projectile
                && projectile.getShooter() instanceof Player shooter) {
            player = shooter;
            String familyId = projectile.getPersistentDataContainer()
                    .get(projectileFamilyKey, PersistentDataType.STRING);
            family = familyFromId(familyId);
        } else {
            return;
        }

        UUID id = player.getUniqueId();
        if (family == null
                || SkillDamageContext.isSkillDamageEvent(id, event.getEntity().getUniqueId(), event)
                || !BukkitCombatTargetPolicy.canGrantWeaponMastery(event.getEntity())) return;
        Long session = sessions.get(id);
        if (session == null) return;

        Integer current = WeaponMasteryRules.masteryForLoadedProfile(mastery.get(id), family.id());
        if (current == null) return;
        event.setDamage(event.getDamage() * WeaponMasteryRules.damageMultiplier(current));
        pendingHits.put(event, new PendingHit(id, player.getName(), session, family, current));
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void onDamageResult(EntityDamageByEntityEvent event) {
        PendingHit hit = pendingHits.remove(event);
        if (hit == null || !WeaponMasteryRules.shouldAwardProgress(
                event.isCancelled(), event.getFinalDamage(), hit.currentMastery())) return;

        String throttleKey = hit.playerId() + ":" + hit.family().id();
        long now = System.nanoTime();
        Long previousGain = lastGain.get(throttleKey);
        if (previousGain != null && !gainIntervalElapsed(now, previousGain)) return;
        lastGain.put(throttleKey, now);

        profiles.addWeaponMastery(
                hit.playerId(), hit.playerName(), hit.family().id(), 1).whenComplete((updated, error) -> {
                    if (error != null) {
                        logger.log(Level.WARNING, "Could not save weapon mastery for " + hit.playerId(), error);
                    }
                    runOnServer(() -> {
                        if (!Long.valueOf(hit.session()).equals(sessions.get(hit.playerId()))
                                || Bukkit.getPlayer(hit.playerId()) == null) return;
                        if (error != null || updated == null) return;
                        mastery.put(hit.playerId(), updated.weaponMastery());
                    });
                });
    }

    private record PendingHit(UUID playerId, String playerName, long session,
                              WeaponFamily family, int currentMastery) {
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent event) {
        UUID id = event.getPlayer().getUniqueId();
        sessions.remove(id);
        mastery.remove(id);
        String prefix = id + ":";
        lastGain.keySet().removeIf(key -> key.startsWith(prefix));
    }

    private WeaponFamily familyFor(ItemStack weapon) {
        if (weapon == null || weapon.getType().isAir()) return null;
        if (itemIdentity != null) {
            var definition = itemIdentity.resolve(weapon);
            if (definition != null && definition.weaponFamilyId() != null) {
                return WeaponFamily.resolve(
                        definition.material(),
                        definition.weaponFamilyId(),
                        itemIdentity.readWeaponFamilyId(weapon));
            }
        }
        return WeaponFamily.from(weapon.getType());
    }

    static boolean gainIntervalElapsed(long now, long previousGain) {
        return now - previousGain >= 1_000_000_000L;
    }

    private void runOnServer(Runnable task) {
        try {
            scheduler.runTask(plugin, task);
        } catch (RuntimeException exception) {
            logger.warning("Could not schedule weapon mastery callback: " + exception.getMessage());
        }
    }

    private static WeaponFamily familyFromId(String id) {
        return WeaponFamily.fromId(id);
    }
}
