package net.therian.core.skills;

import net.kyori.adventure.text.Component;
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

    public SkillScrollListener(Plugin plugin, ProfileService profiles, SkillRegistry registry, SkillScrollFactory scrolls) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.registry = registry;
        this.scrolls = scrolls;
        this.scheduler = plugin.getServer().getScheduler();
        this.logger = plugin.getLogger();
    }

    @EventHandler
    public void onUse(PlayerInteractEvent event) {
        if (event.getHand() != EquipmentSlot.HAND
                || (event.getAction() != org.bukkit.event.block.Action.RIGHT_CLICK_AIR
                && event.getAction() != org.bukkit.event.block.Action.RIGHT_CLICK_BLOCK)) return;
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

        profiles.snapshot(playerId, player.getName()).whenComplete((profile, error) -> runOnServer(playerId, () -> {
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
            Location refundLocation = online.getLocation().clone();
            String playerName = online.getName();
            profiles.learnSkill(playerId, playerName, id).whenComplete((updated, saveError) -> {
                if (saveError != null) {
                    profiles.readPersisted(playerId, playerName).whenComplete((persisted, verifyError) ->
                            runOnServer(playerId, () -> {
                                Player current = Bukkit.getPlayer(playerId);
                                if (verifyError != null) {
                                    logger.severe("Could not verify scroll training outcome for " + playerId
                                            + "; scroll reservation requires recovery: " + verifyError.getMessage());
                                    if (current != null) current.sendMessage(Component.text(
                                            "Не удалось проверить результат обучения. Обратитесь к администрации; свиток не возвращён автоматически."));
                                } else if (persisted.learnedSkills().contains(id)) {
                                    logger.warning("Scroll training was persisted despite a save error for "
                                            + playerId + "; scroll refund was skipped.");
                                    if (current == player) current.sendMessage(Component.text("Вы изучили: " + id));
                                } else {
                                    refundScroll(current == player ? current : null, refundLocation, reserved);
                                    logger.severe("Scroll learning was not persisted for " + playerId
                                            + "; scroll was refunded: " + saveError.getMessage());
                                    if (current != null) current.sendMessage(Component.text("Ошибка сохранения. Свиток возвращён."));
                                }
                                pending.remove(playerId);
                            }));
                    return;
                }

                runOnServer(playerId, () -> {
                    Player current = Bukkit.getPlayer(playerId);
                    if (current == player) current.sendMessage(Component.text("Вы изучили: " + id));
                    pending.remove(playerId);
                });
            });
        }));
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

    private void refundScroll(Player player, Location location, ItemStack reserved) {
        if (player == null) {
            if (location.getWorld() != null) location.getWorld().dropItemNaturally(location, reserved);
            else logger.severe("Cannot refund a skill scroll: original world is unavailable.");
            return;
        }
        var overflow = player.getInventory().addItem(reserved);
        overflow.values().forEach(item -> player.getWorld().dropItemNaturally(player.getLocation(), item));
    }

    private void runOnServer(UUID playerId, Runnable task) {
        try {
            scheduler.runTask(plugin, task);
        } catch (RuntimeException exception) {
            logger.severe("Could not schedule skill scroll completion: " + exception.getMessage()
                    + "; any reserved scroll requires manual reconciliation.");
            // Bukkit state must not be touched from this completion thread.
            pending.remove(playerId);
        }
    }
}
