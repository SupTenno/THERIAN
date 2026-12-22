package net.therian.core.skills;

import net.kyori.adventure.text.Component;
import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.inventory.InventoryDragEvent;
import org.bukkit.event.player.PlayerInteractEntityEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.Plugin;
import org.bukkit.scheduler.BukkitScheduler;

import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.logging.Level;
import java.util.logging.Logger;

public final class MentorListener implements Listener {
    private static final int PRICE_EMERALDS = 5;
    private final Plugin plugin;
    private final ProfileService profiles;
    private final SkillRegistry registry;
    private final NamespacedKey mentorKey;
    private final BukkitScheduler scheduler;
    private final Logger logger;
    private final Set<UUID> pending = ConcurrentHashMap.newKeySet();
    private final java.util.Map<UUID, EmeraldReservation> reservations = new ConcurrentHashMap<>();

    public MentorListener(Plugin plugin, ProfileService profiles, SkillRegistry registry) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.registry = registry;
        this.mentorKey = new NamespacedKey(plugin, "mentor_discipline");
        this.scheduler = plugin.getServer().getScheduler();
        this.logger = plugin.getLogger();
    }

    public void markMentor(Entity entity, TrainingDiscipline discipline) {
        entity.getPersistentDataContainer().set(mentorKey, PersistentDataType.STRING, discipline.name());
        entity.customName(Component.text("Наставник: " + discipline.name()));
        entity.setCustomNameVisible(true);
    }

    @EventHandler(ignoreCancelled = true)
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
    public void onMenuDrag(InventoryDragEvent event) {
        if (event.getView().getTopInventory().getHolder(false) instanceof MentorMenuHolder) {
            // Drag events are separate from clicks and must not move player items into the menu.
            event.setCancelled(true);
        }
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
        SkillDefinition skill = registry.get(skillId);
        if (skill == null) {
            pending.remove(playerId);
            return;
        }

        profiles.snapshot(playerId, player.getName()).whenComplete((profile, error) -> {
            if (error != null) {
                logger.warning("Could not read profile for mentor training: " + error.getMessage());
            }
            runOnServer(() -> {
                Player online = Bukkit.getPlayer(playerId);
                if (online == null || online != player) {
                    pending.remove(playerId);
                    return;
                }
                if (error != null || profile == null
                        || !SkillLearningRules.canLearnFromMentor(profile, skill, holder.discipline(), profile.learnedSkills())) {
                    online.sendMessage(Component.text("Пока вы не соответствуете требованиям или уже знаете это умение."));

                    pending.remove(playerId);
                    return;
                }
                if (!removeEmeralds(online, PRICE_EMERALDS)) {
                    online.sendMessage(Component.text("Нужно " + PRICE_EMERALDS + " изумрудов."));
                    pending.remove(playerId);
                    return;
                }

                EmeraldReservation reservation = new EmeraldReservation(online.getLocation().clone());
                reservations.put(playerId, reservation);
                profiles.learnSkill(playerId, online.getName(), skillId, currentProfile ->
                        SkillLearningRules.canLearnFromMentor(
                                currentProfile, skill, holder.discipline(), currentProfile.learnedSkills()))
                        .whenComplete((updated, saveError) -> {
                            reservation.state.complete(saveError == null);
                            if (saveError != null) {
                                // Log the persistence outcome before scheduling any Bukkit work.
                                if (isSkillLearningRejected(saveError)) {
                                    logger.warning("Mentor learning rejected after eligibility recheck for " + playerId);
                                } else {
                                    logger.log(Level.SEVERE, "Skill learning save failed for " + playerId, saveError);
                                }
                            }
                            runOnServer(() -> {
                                Player current = Bukkit.getPlayer(playerId);
                                if (saveError != null) {
                                    refundEmeralds(current, reservation.location);
                                    if (isSkillLearningRejected(saveError)) {
                                        if (current != null) current.sendMessage(Component.text("Требования изменились до завершения обучения. Изумруды возвращены."));
                                    } else {
                                        if (current != null) current.sendMessage(Component.text("Не удалось сохранить обучение. Изумруды возвращены."));
                                    }
                                } else if (current == player) {
                                    current.sendMessage(Component.text("Изучено умение: " + skillId));
                                }
                                reservations.remove(playerId, reservation);
                                pending.remove(playerId);
                                if (current != null) current.closeInventory();
                            });
                        });
            });
        });
    }

    /**
     * Called on the server thread after ProfileService has drained accepted work.
     * An unknown outcome is not refunded because the skill may already be saved.
     */
    public void close() {
        for (var entry : java.util.Map.copyOf(reservations).entrySet()) {
            UUID playerId = entry.getKey();
            EmeraldReservation reservation = entry.getValue();
            if (!reservations.remove(playerId, reservation)) continue;
            if (reservation.state.shouldRefund()) {
                Player online = Bukkit.getPlayer(playerId);
                refundEmeralds(online, reservation.location);
            } else if (reservation.state.isPending()) {
                logger.severe("Mentor payment outcome is unknown during shutdown for " + playerId
                        + "; emeralds were not refunded to avoid duplicating a learned skill.");
            }
            pending.remove(playerId);
        }
    }

    private static final class EmeraldReservation {
        private final Location location;
        private final SkillResourceReservation state = new SkillResourceReservation();

        private EmeraldReservation(Location location) {
            this.location = location;
        }
    }

    private static boolean isSkillLearningRejected(Throwable error) {
        for (Throwable current = error; current != null; current = current.getCause()) {
            if (current instanceof ProfileService.SkillLearningRejectedException) return true;
        }
        return false;
    }

    private void runOnServer(Runnable task) {
        try {
            scheduler.runTask(plugin, task);
        } catch (RuntimeException exception) {
            logger.severe("Could not schedule mentor completion: " + exception.getMessage());
        }
    }

    private static boolean removeEmeralds(Player player, int amount) {
        ItemStack[] contents = player.getInventory().getStorageContents();
        int total = 0;
        for (ItemStack item : contents) {
            if (item != null && item.getType() == Material.EMERALD) total += item.getAmount();
        }
        if (total < amount) return false;

        int remaining = amount;
        for (int slot = 0; slot < contents.length && remaining > 0; slot++) {
            ItemStack item = contents[slot];
            if (item == null || item.getType() != Material.EMERALD) continue;
            int taken = Math.min(remaining, item.getAmount());
            if (taken == item.getAmount()) contents[slot] = null;
            else item.setAmount(item.getAmount() - taken);
            remaining -= taken;
        }
        player.getInventory().setStorageContents(contents);
        return remaining == 0;
    }

    private void refundEmeralds(Player player, Location location) {
        ItemStack refund = new ItemStack(Material.EMERALD, PRICE_EMERALDS);
        if (player == null) {
            if (location.getWorld() != null) {
                location.getWorld().dropItemNaturally(location, refund);
            } else {
                logger.severe("Cannot refund mentor emeralds: original world is unavailable; "
                        + PRICE_EMERALDS + " emeralds remain unresolved.");
            }
            return;
        }
        var overflow = player.getInventory().addItem(refund);
        overflow.values().forEach(item -> player.getWorld().dropItemNaturally(player.getLocation(), item));
    }
}
