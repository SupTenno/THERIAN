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
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.event.inventory.InventoryDragEvent;
import org.bukkit.event.player.PlayerInteractEntityEvent;
import org.bukkit.inventory.ItemStack;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.Plugin;
import org.bukkit.scheduler.BukkitScheduler;

import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.logging.Logger;

public final class MentorListener implements Listener {
    private static final int PRICE_EMERALDS = 5;
    private static final int MENU_SIZE = 54;
    private static final int SKILLS_PER_PAGE = 45;
    private static final int PREVIOUS_SLOT = 45;
    private static final int CLOSE_SLOT = 49;
    private static final int NEXT_SLOT = 53;

    private final Plugin plugin;
    private final ProfileService profiles;
    private final SkillRegistry registry;
    private final NamespacedKey mentorKey;
    private final BukkitScheduler scheduler;
    private final Logger logger;
    private final Set<UUID> pending = ConcurrentHashMap.newKeySet();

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
        open(event.getPlayer(), discipline, 0);
    }

    private void open(Player player, TrainingDiscipline discipline, int requestedPage) {
        List<SkillDefinition> skills = List.copyOf(registry.forDiscipline(discipline));
        int pageCount = Math.max(1, (skills.size() + SKILLS_PER_PAGE - 1) / SKILLS_PER_PAGE);
        int page = Math.max(0, Math.min(requestedPage, pageCount - 1));
        MentorMenuHolder holder = new MentorMenuHolder(discipline, page, pageCount);
        var inventory = Bukkit.createInventory(holder, MENU_SIZE,
                Component.text("Обучение: " + discipline.name() + " (" + (page + 1) + "/" + pageCount + ")"));
        holder.bind(inventory);

        int start = page * SKILLS_PER_PAGE;
        int end = Math.min(start + SKILLS_PER_PAGE, skills.size());
        for (int index = start; index < end; index++) {
            SkillDefinition skill = skills.get(index);
            int slot = index - start;
            ItemStack icon = new ItemStack(Material.ENCHANTED_BOOK);
            var meta = icon.getItemMeta();
            meta.displayName(Component.text(skill.id()));
            meta.lore(List.of(
                    Component.text("Уровень: " + skill.requiredLevel()),
                    Component.text("Изумруды: " + PRICE_EMERALDS),
                    Component.text("Нажмите, чтобы изучить")));
            icon.setItemMeta(meta);
            inventory.setItem(slot, icon);
            holder.add(slot, skill.id());
        }

        if (page > 0) {
            inventory.setItem(PREVIOUS_SLOT, navigationItem(Material.ARROW, "Предыдущая страница"));
        }
        inventory.setItem(CLOSE_SLOT, navigationItem(Material.BARRIER, "Закрыть"));
        if (page + 1 < pageCount) {
            inventory.setItem(NEXT_SLOT, navigationItem(Material.SPECTRAL_ARROW, "Следующая страница"));
        }
        player.openInventory(inventory);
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
        if (!(event.getWhoClicked() instanceof Player player)
                || event.getClickedInventory() != event.getView().getTopInventory()) return;

        if (event.getSlot() == PREVIOUS_SLOT && holder.page() > 0) {
            open(player, holder.discipline(), holder.page() - 1);
            return;
        }
        if (event.getSlot() == NEXT_SLOT && holder.page() + 1 < holder.pageCount()) {
            open(player, holder.discipline(), holder.page() + 1);
            return;
        }
        if (event.getSlot() == CLOSE_SLOT) {
            player.closeInventory();
            return;
        }

        String skillId = holder.skillAt(event.getSlot());
        UUID playerId = player.getUniqueId();
        if (skillId == null || !pending.add(playerId)) return;
        SkillDefinition skill = registry.get(skillId);
        if (skill == null) {
            pending.remove(playerId);
            return;
        }

        profiles.snapshot(playerId, player.getName()).whenComplete((profile, error) -> runOnServer(playerId, () -> {
            Player online = Bukkit.getPlayer(playerId);
            if (online == null || online != player) {
                pending.remove(playerId);
                return;
            }
            if (error != null || profile == null
                    || !SkillLearningRules.canLearnFromMentor(profile, skill, holder.discipline(), profile.learnedSkills())) {
                online.sendMessage(Component.text("Пока вы не соответствуете требованиям или уже знаете это умение."));
                if (error != null) logger.warning("Could not read profile for mentor training: " + error.getMessage());
                pending.remove(playerId);
                return;
            }
            if (!removeEmeralds(online, PRICE_EMERALDS)) {
                online.sendMessage(Component.text("Нужно " + PRICE_EMERALDS + " изумрудов."));
                pending.remove(playerId);
                return;
            }

            Location refundLocation = online.getLocation().clone();
            String playerName = online.getName();
            profiles.learnSkill(playerId, playerName, skillId).whenComplete((updated, saveError) -> {
                if (saveError != null) {
                    profiles.readPersisted(playerId, playerName).whenComplete((persisted, verifyError) ->
                            runOnServer(playerId, () -> {
                                Player current = Bukkit.getPlayer(playerId);
                                if (verifyError != null) {
                                    logger.severe("Could not verify mentor training outcome for " + playerId
                                            + "; emerald reservation requires recovery: " + verifyError.getMessage());
                                    if (current != null) current.sendMessage(Component.text(
                                            "Не удалось проверить результат обучения. Обратитесь к администрации; изумруды не возвращены автоматически."));
                                } else if (persisted.learnedSkills().contains(skillId)) {
                                    logger.warning("Mentor training was persisted despite a save error for "
                                            + playerId + "; emerald refund was skipped.");
                                    if (current == player) current.sendMessage(Component.text("Изучено умение: " + skillId));
                                } else {
                                    refundEmeralds(current == player ? current : null, refundLocation);
                                    logger.severe("Skill learning was not persisted for " + playerId
                                            + "; emeralds were refunded: " + saveError.getMessage());
                                    if (current != null) current.sendMessage(Component.text(
                                            "Не удалось сохранить обучение. Изумруды возвращены."));
                                }
                                pending.remove(playerId);
                                if (current != null) current.closeInventory();
                            }));
                    return;
                }

                runOnServer(playerId, () -> {
                    Player current = Bukkit.getPlayer(playerId);
                    if (current == player) current.sendMessage(Component.text("Изучено умение: " + skillId));
                    pending.remove(playerId);
                    if (current != null) current.closeInventory();
                });
            });
        }));
    }

    private static ItemStack navigationItem(Material material, String name) {
        ItemStack item = new ItemStack(material);
        var meta = item.getItemMeta();
        meta.displayName(Component.text(name));
        item.setItemMeta(meta);
        return item;
    }

    private void runOnServer(UUID playerId, Runnable task) {
        try {
            scheduler.runTask(plugin, task);
        } catch (RuntimeException exception) {
            logger.severe("Could not schedule mentor completion: " + exception.getMessage()
                    + "; any reserved emeralds require manual reconciliation.");
            // Bukkit state must not be touched from this completion thread.
            // The server is stopping or its scheduler is unavailable.
            pending.remove(playerId);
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
                logger.severe("Cannot refund mentor emeralds: original world is unavailable.");
            }
            return;
        }
        var overflow = player.getInventory().addItem(refund);
        overflow.values().forEach(item -> player.getWorld().dropItemNaturally(player.getLocation(), item));
    }
}
