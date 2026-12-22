package net.therian.core.skills;

import net.kyori.adventure.text.Component;
import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.plugin.Plugin;
import org.bukkit.scheduler.BukkitScheduler;

import java.util.UUID;
import java.util.logging.Level;
import java.util.logging.Logger;

public final class SkillScrollListener implements Listener {
    private final Plugin plugin;
    private final ProfileService profiles;
    private final SkillRegistry registry;
    private final SkillScrollFactory scrolls;
    private final TrainingTransactionCoordinator transactions;
    private final BukkitScheduler scheduler;
    private final Logger logger;

    public SkillScrollListener(
            Plugin plugin,
            ProfileService profiles,
            SkillRegistry registry,
            SkillScrollFactory scrolls,
            TrainingTransactionCoordinator transactions
    ) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.registry = registry;
        this.scrolls = scrolls;
        this.transactions = transactions;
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
        if (!transactions.claim(playerId)) return;

        String playerName = player.getName();
        profiles.snapshot(playerId, playerName).whenComplete((profile, error) -> {
            if (error != null) {
                logger.log(Level.WARNING, "Could not read profile for scroll use: " + playerId, error);
            } else if (profile == null) {
                logger.warning("Could not read profile for scroll use: empty profile for " + playerId);
            }
            runOnServer(playerId, () -> {
                Player online = Bukkit.getPlayer(playerId);
                if (online == null || online != player) {
                    transactions.release(playerId);
                    return;
                }
                if (error != null || profile == null) {
                    online.sendMessage(Component.text("Не удалось проверить профиль. Попробуйте позже."));
                    transactions.release(playerId);
                    return;
                }
                if (!SkillLearningRules.canLearnFromScroll(profile, skill, true, profile.learnedSkills())) {
                    online.sendMessage(Component.text("Вы не соответствуете требованиям свитка или уже знаете это умение."));
                    transactions.release(playerId);
                    return;
                }

                TrainingInventoryReservation reservation;
                try {
                    reservation = TrainingInventoryReservation.scroll(
                            online.getInventory().getStorageContents(), scrolls, id);
                } catch (RuntimeException exception) {
                    logger.log(java.util.logging.Level.SEVERE,
                            "Could not capture scroll inventory reservation for " + playerId, exception);
                    online.sendMessage(Component.text("Не удалось проверить инвентарь. Попробуйте позже."));
                    transactions.release(playerId);
                    return;
                }
                if (reservation == null) {
                    online.sendMessage(Component.text("Свиток должен находиться в инвентаре."));
                    transactions.release(playerId);
                    return;
                }

                try {
                    transactions.begin(
                        online,
                        id,
                        TrainingTransactionRecord.Source.SCROLL,
                        TrainingTransactionRecord.ResourceKind.SKILL_SCROLL,
                        1,
                        reservation,
                        (current, outcome) -> {
                            switch (outcome) {
                                case LEARNED -> current.sendMessage(Component.text("Вы изучили: " + id));
                                case REFUNDED -> current.sendMessage(Component.text(
                                        "Не удалось сохранить обучение. Свиток возвращён."));
                                case NOT_RESERVED -> current.sendMessage(Component.text(
                                        "Инвентарь изменился. Свиток не списан, обучение не началось."));
                                case RECOVERY_REQUIRED -> current.sendMessage(Component.text(
                                        "Не удалось безопасно завершить обучение. Обратитесь к администрации; повторное использование свитков временно заблокировано."));
                            }
                        }
                    );
                } catch (RuntimeException exception) {
                    logger.log(java.util.logging.Level.SEVERE,
                            "Could not start scroll training transaction for " + playerId, exception);
                    transactions.release(playerId);
                    online.sendMessage(Component.text("Не удалось начать обучение. Свиток не списан."));
                }
            });
        });
    }

    private void runOnServer(UUID playerId, Runnable task) {
        try {
            scheduler.runTask(plugin, task);
        } catch (RuntimeException exception) {
            logger.log(Level.WARNING, "Could not schedule skill scroll profile callback for " + playerId, exception);
            transactions.release(playerId);
        }
    }
}
