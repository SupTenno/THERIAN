package net.therian.core.skills;

import net.therian.core.profile.ProfileService;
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

import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

public final class WeaponMasteryListener implements Listener {
    private final Plugin plugin;
    private final ProfileService profiles;
    private final NamespacedKey projectileFamilyKey;
    private final Map<UUID, Map<String, Integer>> mastery = new ConcurrentHashMap<>();
    private final Map<String, Long> lastGain = new ConcurrentHashMap<>();

    public WeaponMasteryListener(Plugin plugin, ProfileService profiles) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.projectileFamilyKey = new NamespacedKey(plugin, "projectile_weapon_family");
    }

    @EventHandler
    public void onJoin(PlayerJoinEvent event) {
        Player player = event.getPlayer();
        profiles.snapshot(player.getUniqueId(), player.getName()).thenAccept(profile ->
                mastery.put(player.getUniqueId(), profile.weaponMastery()));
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
        Map<String, Integer> values = mastery.get(player.getUniqueId());
        int current = values == null ? 0 : values.getOrDefault(family.id(), 0);
        event.setDamage(event.getDamage() * WeaponMasteryRules.damageMultiplier(current));

        String throttleKey = player.getUniqueId() + ":" + family.id();
        long now = System.currentTimeMillis();
        if (now - lastGain.getOrDefault(throttleKey, 0L) < 1000L) return;
        lastGain.put(throttleKey, now);
        profiles.addWeaponMastery(player.getUniqueId(), player.getName(), family.id(), 1)
                .thenAccept(updated -> mastery.put(player.getUniqueId(), updated.weaponMastery()))
                .exceptionally(error -> {
                    plugin.getLogger().warning("Could not save weapon mastery for "
                            + player.getUniqueId() + ": " + error.getMessage());
                    return null;
                });
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent event) {
        UUID id = event.getPlayer().getUniqueId();
        mastery.remove(id);
        String prefix = id + ":";
        lastGain.keySet().removeIf(key -> key.startsWith(prefix));
    }

    private static WeaponFamily familyFromId(String id) {
        if (id == null) return null;
        for (WeaponFamily family : WeaponFamily.values())
            if (family.id().equals(id)) return family;
        return null;
    }
}
