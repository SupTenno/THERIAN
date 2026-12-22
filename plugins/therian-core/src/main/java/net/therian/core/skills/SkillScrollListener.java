package net.therian.core.skills;

import net.kyori.adventure.text.Component;
import net.therian.core.BukkitThreadGuard;
import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.Location;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.plugin.Plugin;
import org.bukkit.scheduler.BukkitScheduler;

import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.logging.Logger;

public final class SkillScrollListener implements Listener {
    private final Plugin plugin;
    private final ProfileService profiles;
    private final SkillRegistry registry;
    private final SkillScrollFactory scrolls;
    private final BukkitScheduler scheduler;
    private final Logger logger;
    private final Set<UUID> pending = ConcurrentHashMap.newKeySet();
    private final java.util.Map<UUID, ScrollReservation> reservations = new ConcurrentHashMap<>();

    public SkillScrollListener(Plugin plugin, ProfileService profiles, SkillRegistry registry, SkillScrollFactory scrolls) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.registry = registry;
        this.scrolls = scrolls;
        this.scheduler = plugin.getServer().getScheduler();
        this.logger = plugin.getLogger();
    }

    @EventHandler(ignoreCancelled = true)
    public void onUse(PlayerInteractEvent event) {
        if (event.getHand() != EquipmentSlot.HAND) return;
        String id = scrolls.read(event.getItem());
        if (id == null) return;
        event.setCancelled(true);

        Player player = event.getPlayer();
        SkillDefinition skill = registry.get(id);
        if (skill == null || skill.source() != SkillSource.SCROLL) {
            player.sendMessage(Component.text("Неизвестный или недействительный свиток."));
            return;
        }
        UUID playerId = player.getUniqueId();
        if (!pending.add(playerId)) return;

        profiles.snapshot(playerId, player.getName()).whenComplete((profile, error) -> runOnServer(() -> {
            Player online = Bukkit.getPlayer(playerId);
            if (online == null || online != player) {
                pending.remove(playerId);
                return;
            }
            if (error != null || profile == null
                    || !SkillLearningRules.canLearnFromScroll(profile, skill, true, profile.learnedSkills())) {
                online.sendMessage(Component.text("Вы не соответствуете требованиям свитка или уже знаете это умение."));
                if (error != null) logger.warning("Could not read profile for scroll use: " + error.getMessage());
                pending.remove(playerId);
                return;
            }

            // Reserve one matching PDC-tagged scroll before asynchronous persistence.
            ItemStack reserved = removeOneScroll(online, id);
            if (reserved == null) {
                online.sendMessage(Component.text("Свиток должен находиться в инвентаре."));
                pending.remove(playerId);
                return;
            }
            ScrollReservation reservation = new ScrollReservation(
                    player, online.getLocation().clone(), reserved);
            reservations.put(playerId, reservation);
            profiles.learnSkill(playerId, online.getName(), id, currentProfile ->
                    SkillLearningRules.canLearnFromScroll(
                            currentProfile, skill, true, currentProfile.learnedSkills()))
                    .whenComplete((updated, saveError) -> {
                        reservation.state.complete(saveError == null);
                        runOnServer(() -> {
                            Player current = Bukkit.getPlayer(playerId);
                            boolean currentSession = SkillCallbackSessionGuard.isCurrentSession(player, current);
                            if (saveError != null) {
                                refundScroll(currentSession ? current : null,
                                        reservation.location, reservation.item);
                                if (isSkillLearningRejected(saveError)) {
                                    logger.warning("Scroll learning rejected after eligibility recheck for " + playerId);
                                    if (currentSession) current.sendMessage(Component.text("Требования изменились до завершения обучения. Свиток возвращён."));
                                } else {
                                    logger.severe("Scroll learning save failed for " + playerId + ": " + saveError.getMessage());
                                    if (currentSession) current.sendMessage(Component.text("Ошибка сохранения. Свиток возвращён."));
                                }
                            } else if (currentSession) {
                                current.sendMessage(Component.text("Вы изучили: " + id));
                            }
                            reservations.remove(playerId, reservation);
                            pending.remove(playerId);
                        }, () -> logger.severe("Could not dispatch scroll completion; reservation retained for shutdown recovery for " + playerId)));
                    });
        }, () -> pending.remove(playerId)));
    }

    private ItemStack removeOneScroll(Player player, String skillId) {
        ItemStack[] contents = player.getInventory().getStorageContents();
        for (int slot = 0; slot < contents.length; slot++) {
            ItemStack item = contents[slot];
            if (!skillId.equals(scrolls.read(item))) continue;
            ItemStack reserved = item.clone();
            reserved.setAmount(1);
            if (item.getAmount() == 1) contents[slot] = null;
            else item.setAmount(item.getAmount() - 1);
            player.getInventory().setStorageContents(contents);
            return reserved;
        }
        return null;
    }

    /**
     * Called on the server thread after ProfileService has drained accepted work.
     * Unresolved reservations are deliberately not refunded: the save outcome is
     * unknown, and refunding could duplicate a scroll for an already learned skill.
     */
    public void close() {
        BukkitThreadGuard.requirePrimaryThread("SkillScrollListener.close");
        for (var entry : java.util.Map.copyOf(reservations).entrySet()) {
            UUID playerId = entry.getKey();
            ScrollReservation reservation = entry.getValue();
            if (!reservations.remove(playerId, reservation)) continue;
            if (reservation.state.shouldRefund()) {
                Player online = Bukkit.getPlayer(playerId);
                refundScroll(online == reservation.owner ? online : null,
                        reservation.location, reservation.item);
            } else if (reservation.state.isPending()) {
                logger.severe("Skill scroll reservation outcome is unknown during shutdown for " + playerId
                        + "; scroll was not refunded to avoid duplicating a learned skill.");
            }
            pending.remove(playerId);
        }
    }

    private static final class ScrollReservation {
        private final Player owner;
        private final Location location;
        private final ItemStack item;
        private final SkillResourceReservation state = new SkillResourceReservation();

        private ScrollReservation(Player owner, Location location, ItemStack item) {
            this.owner = owner;
            this.location = location;
            this.item = item;
        }
    }

    private void refundScroll(Player player, Location location, ItemStack reserved) {
        if (player == null) {
            if (location.getWorld() != null) location.getWorld().dropItemNaturally(location, reserved);
            else logger.severe("Cannot refund a skill scroll: original world is unavailable.");
            return;
        }
        var overflow = player.getInventory().addItem(reserved);
        overflow.values().forEach(item -> player.getWorld().dropItemNaturally(player.getLocation(), item));
    }

    private static boolean isSkillLearningRejected(Throwable error) {
        for (Throwable current = error; current != null; current = current.getCause()) {
            if (current instanceof ProfileService.SkillLearningRejectedException) return true;
        }
        return false;
    }

    private void runOnServer(Runnable task, Runnable onRejected) {
        try {
            scheduler.runTask(plugin, task);
        } catch (RuntimeException exception) {
            logger.severe("Could not schedule skill scroll completion: " + exception.getMessage());
            try {
                onRejected.run();
            } catch (RuntimeException rejectionFailure) {
                logger.severe("Could not record rejected scroll callback: " + rejectionFailure.getMessage());
            }
        }
    }

    private void runOnServer(Runnable task) {
        runOnServer(task, () -> { });
    }
}
