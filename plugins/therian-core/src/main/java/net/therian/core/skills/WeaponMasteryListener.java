package net.therian.core.skills;

import net.therian.core.profile.ProfileService;
import org.bukkit.entity.Player;
import org.bukkit.entity.Projectile;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.entity.EntityDamageByEntityEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.plugin.Plugin;

import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

public final class WeaponMasteryListener implements Listener {
    private final Plugin plugin;
    private final ProfileService profiles;
    private final Map<UUID, Map<String, Integer>> mastery = new ConcurrentHashMap<>();
    private final Map<String, Long> lastGain = new ConcurrentHashMap<>();

    public WeaponMasteryListener(Plugin plugin, ProfileService profiles) {
        this.plugin = plugin; this.profiles = profiles;
    }

    @EventHandler
    public void onJoin(PlayerJoinEvent event) {
        Player player = event.getPlayer();
        profiles.snapshot(player.getUniqueId(), player.getName()).thenAccept(profile ->
                mastery.put(player.getUniqueId(), profile.weaponMastery()));
    }

    @EventHandler
    public void onDamage(EntityDamageByEntityEvent event) {
        Player player;
        if (event.getDamager() instanceof Player direct) player = direct;
        else if (event.getDamager() instanceof Projectile projectile && projectile.getShooter() instanceof Player shooter) player = shooter;
        else return;
        WeaponFamily family = WeaponFamily.from(player.getInventory().getItemInMainHand().getType());
        if (family == null) return;
        Map<String, Integer> values = mastery.get(player.getUniqueId());
        int current = values == null ? 0 : values.getOrDefault(family.id(), 0);
        event.setDamage(event.getDamage() * WeaponMasteryRules.damageMultiplier(current));

        String throttleKey = player.getUniqueId() + ":" + family.id();
        long now = System.currentTimeMillis();
        if (now - lastGain.getOrDefault(throttleKey, 0L) < 1000L) return;
        lastGain.put(throttleKey, now);
        profiles.addWeaponMastery(player.getUniqueId(), player.getName(), family.id(), 1)
                .thenAccept(updated -> mastery.put(player.getUniqueId(), updated.weaponMastery()));
    }
}
