package net.therian.core.skills;

import net.kyori.adventure.text.Component;
import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.player.PlayerInteractEntityEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.Plugin;
import org.bukkit.scheduler.BukkitScheduler;

import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.logging.Logger;

public final class MentorListener implements Listener {
    private static final int PRICE_EMERALDS = 5;
    private final Plugin plugin;
    private final ProfileService profiles;
    private final SkillRegistry registry;
    private final TrainingTransactionCoordinator transactions;
    private final NamespacedKey mentorKey;
    private final BukkitScheduler scheduler;
    private final Logger logger;
    private final Set<UUID> pending = ConcurrentHashMap.newKeySet();

    public MentorListener(Plugin plugin, ProfileService profiles, SkillRegistry registry,
                          TrainingTransactionCoordinator transactions) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.registry = registry;
        this.transactions = transactions;
        this.mentorKey = new NamespacedKey(plugin, "mentor_discipline");
        this.scheduler = plugin.getServer().getScheduler();
        this.logger = plugin.getLogger();
    }

    public void markMentor(Entity entity, TrainingDiscipline discipline) {
        entity.getPersistentDataContainer().set(mentorKey, PersistentDataType.STRING, discipline.name());
        entity.customName(Component.text("Наставник: " + discipline.name()));
        entity.setCustomNameVisible(true);
    }

    @EventHandler
    public void onMentorInteract(PlayerInteractEntityEvent event) {
        if (event.getHand() != EquipmentSlot.HAND) return;
        String raw = event.getRightClicked().getPersistentDataContainer().get(mentorKey, PersistentDataType.STRING);
        if (raw == null) return;
        TrainingDiscipline discipline;
        try {
            discipline = TrainingDiscipline.valueOf(raw);
        } catch (IllegalArgumentException ignored) {
            return;
        }
        event.setCancelled(true);
        open(event.getPlayer(), discipline);
    }

    private void open(Player player, TrainingDiscipline discipline) {
        MentorMenuHolder holder = new MentorMenuHolder(discipline);
        var skills = registry.forDiscipline(discipline);
        int size = Math.max(9, Math.min(54, ((skills.size() + 8) / 9) * 9));
        var inventory = Bukkit.createInventory(holder, size, Component.text("Обучение: " + discipline.name()));
        holder.bind(inventory);
        int slot = 0;
        for (SkillDefinition skill : skills) {
            if (slot >= size) break;
            ItemStack icon = new ItemStack(Material.ENCHANTED_BOOK);
            var meta = icon.getItemMeta();
            meta.displayName(Component.text(skill.id()));
            meta.lore(java.util.List.of(
                    Component.text("Уровень: " + skill.requiredLevel()),
                    Component.text("Изумруды: " + PRICE_EMERALDS),
                    Component.text("Нажмите, чтобы изучить")));
            icon.setItemMeta(meta);
            inventory.setItem(slot, icon);
            holder.add(slot++, skill.id());
        }
        player.openInventory(inventory);
    }

    @EventHandler
    public void onMenuClick(InventoryClickEvent event) {
        if (!(event.getView().getTopInventory().getHolder(false) instanceof MentorMenuHolder holder)) return;
        event.setCancelled(true);
        if (!(event.getWhoClicked() instanceof Player player) || event.getClickedInventory() == null
                || event.getClickedInventory() != event.getView().getTopInventory()) return;

        String skillId = holder.skillAt(event.getSlot());
        UUID playerId = player.getUniqueId();
        if (skillId == null || !pending.add(playerId)) return;
        if (!transactions.claim(playerId)) {
            pending.remove(playerId);
            return;
        }
        SkillDefinition skill = registry.get(skillId);
        if (skill == null) {
            pending.remove(playerId);
            transactions.release(playerId);
            return;
        }

        String playerName = player.getName();
        profiles.snapshot(playerId, playerName).whenComplete((profile, error) -> runOnServer(playerId, () -> {
            Player online = Bukkit.getPlayer(playerId);
            if (online == null || online != player) {
                pending.remove(playerId);
                transactions.release(playerId);
                return;
            }
            if (error != null || profile == null) {
                online.sendMessage(Component.text("Не удалось проверить профиль. Попробуйте позже."));
                if (error != null) logger.warning("Could not read profile for mentor training: " + error.getMessage());
                pending.remove(playerId);
                transactions.release(playerId);
                return;
            }
            if (!SkillLearningRules.canLearnFromMentor(profile, skill, holder.discipline(), profile.learnedSkills())) {
                online.sendMessage(Component.text("Пока вы не соответствуете требованиям или уже знаете это умение."));
                pending.remove(playerId);
                transactions.release(playerId);
                return;
            }

            TrainingInventoryReservation reservation;
            try {
                reservation = TrainingInventoryReservation.emeralds(
                        online.getInventory().getStorageContents(), PRICE_EMERALDS);
            } catch (RuntimeException exception) {
                logger.log(java.util.logging.Level.SEVERE,
                        "Could not capture mentor inventory reservation for " + playerId, exception);
                online.sendMessage(Component.text("Не удалось проверить инвентарь. Попробуйте позже."));
                pending.remove(playerId);
                transactions.release(playerId);
                return;
            }
            if (reservation == null) {
                online.sendMessage(Component.text("Нужно " + PRICE_EMERALDS + " изумрудов."));
                pending.remove(playerId);
                transactions.release(playerId);
                return;
            }

            try {
                transactions.begin(online, skillId,
                        TrainingTransactionRecord.Source.MENTOR,
                        TrainingTransactionRecord.ResourceKind.EMERALD,
                        PRICE_EMERALDS, reservation,
                        (current, outcome) -> {
                            switch (outcome) {
                                case LEARNED -> current.sendMessage(Component.text("Изучено умение: " + skillId));
                                case REFUNDED -> current.sendMessage(Component.text(
                                        "Не удалось сохранить обучение. Изумруды возвращены."));
                                case NOT_RESERVED -> current.sendMessage(Component.text(
                                        "Инвентарь изменился. Обучение не началось, изумруды не списаны."));
                                case RECOVERY_REQUIRED -> current.sendMessage(Component.text(
                                        "Не удалось безопасно завершить обучение. Обратитесь к администрации; повторное обучение временно заблокировано."));
                            }
                            current.closeInventory();
                        });
            } catch (RuntimeException exception) {
                logger.log(java.util.logging.Level.SEVERE,
                        "Could not start mentor training transaction for " + playerId, exception);
                pending.remove(playerId);
                transactions.release(playerId);
                online.sendMessage(Component.text("Не удалось начать обучение. Изумруды не списаны."));
            }
        }));
    }

    private void runOnServer(UUID playerId, Runnable task) {
        try {
            scheduler.runTask(plugin, task);
        } catch (RuntimeException exception) {
            logger.severe("Could not schedule mentor completion: " + exception.getMessage());
            pending.remove(playerId);
            transactions.release(playerId);
        }
    }
        try {
            scheduler.runTask(plugin, task);
        } catch (RuntimeException exception) {
            logger.severe("Could not schedule mentor completion: " + exception.getMessage());
        }
    }

}
