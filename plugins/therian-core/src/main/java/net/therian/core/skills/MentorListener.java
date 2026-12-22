package net.therian.core.skills;

import net.kyori.adventure.text.Component;
import net.therian.core.BukkitThreadGuard;
import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.ClickType;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.inventory.InventoryDragEvent;
import org.bukkit.event.player.PlayerInteractEntityEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.Inventory;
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
    private static final int MENU_SIZE = 54;
    private static final int PREVIOUS_PAGE_SLOT = 45;
    private static final int PAGE_INDICATOR_SLOT = 49;
    private static final int NEXT_PAGE_SLOT = 53;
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
        BukkitThreadGuard.requirePrimaryThread("MentorListener.markMentor");
        if (entity == null || discipline == null) {
            throw new IllegalArgumentException("Mentor entity and discipline are required");
        }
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
        open(player, discipline, 0);
    }

    private void open(Player player, TrainingDiscipline discipline, int pageIndex) {
        var skills = java.util.List.copyOf(registry.forDiscipline(discipline));
        MentorMenuPaging.PageRange page = MentorMenuPaging.range(skills.size(), pageIndex);
        MentorMenuHolder holder = new MentorMenuHolder(
                discipline, page.pageIndex(), page.pageCount());
        var inventory = Bukkit.createInventory(
                holder, MENU_SIZE, Component.text("Обучение: " + discipline.name()));
        holder.bind(inventory);

        for (int index = page.fromIndex(); index < page.toIndex(); index++) {
            SkillDefinition skill = skills.get(index);
            int slot = index - page.fromIndex();
            ItemStack icon = new ItemStack(Material.ENCHANTED_BOOK);
            var meta = icon.getItemMeta();
            if (meta == null) {
                logger.severe("Could not create mentor skill icon for " + skill.id());
                continue;
            }
            meta.displayName(Component.text(skill.id()));
            java.util.List<Component> lore = new java.util.ArrayList<>();
            SkillRequirementLore.lines(skill).stream().map(Component::text).forEach(lore::add);
            lore.add(Component.text("Изумруды: " + PRICE_EMERALDS));
            lore.add(Component.text("Нажмите, чтобы изучить"));
            meta.lore(lore);
            if (!icon.setItemMeta(meta)) {
                logger.severe("Could not apply mentor skill icon metadata for " + skill.id());
                continue;
            }
            inventory.setItem(slot, icon);
            holder.add(slot, skill.id());
        }

        inventory.setItem(PAGE_INDICATOR_SLOT, menuControl(
                Material.PAPER, "Страница " + (page.pageIndex() + 1) + " из " + page.pageCount()));
        if (page.pageIndex() > 0) {
            inventory.setItem(PREVIOUS_PAGE_SLOT, menuControl(Material.ARROW, "Предыдущая страница"));
        }
        if (page.pageIndex() + 1 < page.pageCount()) {
            inventory.setItem(NEXT_PAGE_SLOT, menuControl(Material.ARROW, "Следующая страница"));
        }
        player.openInventory(inventory);
    }

    private void openPageNextTick(Player player, MentorMenuHolder currentHolder, int pageIndex) {
        UUID playerId = player.getUniqueId();
        runOnServer(() -> {
            Player online = Bukkit.getPlayer(playerId);
            if (online != player
                    || online.getOpenInventory().getTopInventory().getHolder(false) != currentHolder) {
                return;
            }
            open(online, currentHolder.discipline(), pageIndex);
        });
    }

    private static ItemStack menuControl(Material material, String name) {
        ItemStack item = new ItemStack(material);
        var meta = item.getItemMeta();
        if (meta == null) {
            throw new IllegalStateException("Could not create mentor menu control metadata");
        }
        meta.displayName(Component.text(name));
        if (!item.setItemMeta(meta)) {
            throw new IllegalStateException("Could not apply mentor menu control metadata");
        }
        return item;
    }

    @EventHandler
    public void onMenuDrag(InventoryDragEvent event) {
        if (event.getView().getTopInventory().getHolder(false) instanceof MentorMenuHolder) {
            event.setCancelled(true);
        }
    }

    @EventHandler
    public void onMenuClick(InventoryClickEvent event) {
        if (!(event.getView().getTopInventory().getHolder(false) instanceof MentorMenuHolder holder)) return;
        event.setCancelled(true);
        if (!(event.getWhoClicked() instanceof Player player) || event.getClickedInventory() == null
                || event.getClickedInventory() != event.getView().getTopInventory()
                || !isExplicitMentorClick(event.getClick())) return;

        int clickedSlot = event.getSlot();
        if (clickedSlot == PREVIOUS_PAGE_SLOT) {
            MentorMenuPaging.PageRange page = MentorMenuPaging.range(
                    registry.forDiscipline(holder.discipline()).size(), holder.pageIndex());
            int previousPage = MentorMenuPaging.previousPage(page);
            if (previousPage >= 0) {
                openPageNextTick(player, holder, previousPage);
            }
            return;
        }
        if (clickedSlot == NEXT_PAGE_SLOT) {
            MentorMenuPaging.PageRange page = MentorMenuPaging.range(
                    registry.forDiscipline(holder.discipline()).size(), holder.pageIndex());
            int nextPage = MentorMenuPaging.nextPage(page);
            if (nextPage >= 0) {
                openPageNextTick(player, holder, nextPage);
            }
            return;
        }
        if (clickedSlot < 0 || clickedSlot >= MentorMenuPaging.SKILLS_PER_PAGE) return;

        String skillId = holder.skillAt(clickedSlot);
        Inventory requestedInventory = event.getView().getTopInventory();
        UUID playerId = player.getUniqueId();
        if (skillId == null || !pending.add(playerId)) return;
        SkillDefinition skill = registry.get(skillId);
        if (skill == null) {
            pending.remove(playerId);
            return;
        }

        profiles.snapshot(playerId, player.getName()).whenComplete((profile, error) -> {
            if (error != null) {
                logger.log(Level.WARNING, "Could not read profile for mentor training", error);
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
                                if (isSkillLearningRejected(saveError)) {
                                    logger.warning("Mentor learning rejected after eligibility recheck for " + playerId);
                                } else {
                                    logger.log(Level.SEVERE, "Skill learning save failed for " + playerId, saveError);
                                }
                            }
                            runOnServer(() -> {
                                Player current = Bukkit.getPlayer(playerId);
                                boolean currentSession = SkillCallbackSessionGuard.isCurrentSession(player, current);
                                if (saveError != null) {
                                    refundEmeralds(current, reservation.location);
                                    if (isSkillLearningRejected(saveError)) {
                                        if (currentSession) current.sendMessage(Component.text("Требования изменились до завершения обучения. Изумруды возвращены."));
                                    } else {
                                        if (currentSession) current.sendMessage(Component.text("Не удалось сохранить обучение. Изумруды возвращены."));
                                    }
                                } else if (currentSession) {
                                    current.sendMessage(Component.text("Изучено умение: " + skillId));
                                }
                                reservations.remove(playerId, reservation);
                                pending.remove(playerId);
                                if (SkillCallbackSessionGuard.isCurrentSessionAndView(
                                        player, current, requestedInventory,
                                        current == null ? null : current.getOpenInventory().getTopInventory())) {
                                    current.closeInventory();
                                }
                            });
                        });
            });
        });
    }

    static boolean isExplicitMentorClick(ClickType clickType) {
        return clickType == ClickType.LEFT || clickType == ClickType.RIGHT;
    }

    /**
     * Called on the server thread after ProfileService has drained accepted work.
     * An unknown outcome is not refunded because the skill may already be saved.
     */
    public void close() {
        BukkitThreadGuard.requirePrimaryThread("MentorListener.close");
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
            if (location.getWorld() == null) {
                logger.severe("Cannot refund mentor emeralds: original world is unavailable; "
                        + PRICE_EMERALDS + " emeralds remain unresolved.");
                return;
            }
            location.getWorld().dropItemNaturally(location, refund);
            return;
        }
        var overflow = player.getInventory().addItem(refund);
        overflow.values().forEach(item -> player.getWorld().dropItemNaturally(player.getLocation(), item));
    }
}
