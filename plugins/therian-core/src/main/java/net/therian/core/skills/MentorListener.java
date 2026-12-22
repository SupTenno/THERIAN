package net.therian.core.skills;

import net.kyori.adventure.text.Component;
import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.Location;
import org.bukkit.NamespacedKey;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.player.PlayerInteractEntityEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.inventory.ItemStack;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.Plugin;

import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

public final class MentorListener implements Listener {
    private static final int PRICE_EMERALDS = 5;
    private final Plugin plugin;
    private final ProfileService profiles;
    private final SkillRegistry registry;
    private final NamespacedKey mentorKey;
    private final Set<UUID> pending = ConcurrentHashMap.newKeySet();

    public MentorListener(Plugin plugin, ProfileService profiles, SkillRegistry registry) {
        this.plugin = plugin;
        this.profiles = profiles;
        this.registry = registry;
        mentorKey = new NamespacedKey(plugin, "mentor_discipline");
    }

    public void markMentor(Entity entity, TrainingDiscipline discipline) {
        entity.getPersistentDataContainer().set(mentorKey, PersistentDataType.STRING, discipline.name());
        entity.customName(Component.text("Наставник: " + discipline.name()));
        entity.setCustomNameVisible(true);
    }

    @EventHandler
    public void onMentorInteract(PlayerInteractEntityEvent event) {
        String raw = event.getRightClicked().getPersistentDataContainer().get(mentorKey, PersistentDataType.STRING);
        if (raw == null) return;
        TrainingDiscipline discipline;
        try { discipline = TrainingDiscipline.valueOf(raw); }
        catch (IllegalArgumentException ignored) { return; }
        event.setCancelled(true);
        open(event.getPlayer(), discipline);
    }

    private void open(Player player, TrainingDiscipline discipline) {
        MentorMenuHolder holder = new MentorMenuHolder(discipline);
        var skills = registry.forDiscipline(discipline);
        int size = Math.max(9, ((skills.size() + 8) / 9) * 9);
        var inventory = Bukkit.createInventory(holder, Math.min(54, size),
                Component.text("Обучение: " + discipline.name()));
        holder.bind(inventory);
        int slot = 0;
        for (SkillDefinition skill : skills) {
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
        if (skillId == null || !pending.add(player.getUniqueId())) return;
        SkillDefinition skill = registry.get(skillId);
        if (skill == null) { pending.remove(player.getUniqueId()); return; }

        profiles.snapshot(player.getUniqueId(), player.getName()).whenComplete((profile, error) ->
                Bukkit.getScheduler().runTask(plugin, () -> {
                    if (!player.isOnline()) { pending.remove(player.getUniqueId()); return; }
                    if (error != null) {
                        player.sendMessage(Component.text("Не удалось загрузить профиль."));
                        pending.remove(player.getUniqueId());
                        return;
                    }
                    if (!SkillLearningRules.canLearnFromMentor(profile, skill, holder.discipline(), profile.learnedSkills())) {
                        player.sendMessage(Component.text("Пока вы не соответствуете требованиям или уже знаете это умение."));
                        pending.remove(player.getUniqueId());
                        return;
                    }
                    // Reserve the cost before async persistence, so moving inventory items
                    // cannot turn a successful lesson into a free one.
                    if (!removeEmeralds(player, PRICE_EMERALDS)) {
                        player.sendMessage(Component.text("Нужно " + PRICE_EMERALDS + " изумрудов."));
                        pending.remove(player.getUniqueId());
                        return;
                    }
                    Location refundLocation = player.getLocation().clone();
                    profiles.learnSkill(player.getUniqueId(), player.getName(), skillId).whenComplete((updated, saveError) ->
                            Bukkit.getScheduler().runTask(plugin, () -> {
                                if (saveError != null) {
                                    refundEmeralds(player, refundLocation);
                                    player.sendMessage(Component.text("Не удалось сохранить обучение. Изумруды возвращены."));
                                    plugin.getLogger().severe("Skill learning save failed: " + saveError.getMessage());
                                } else {
                                    player.sendMessage(Component.text("Изучено умение: " + skillId));
                                }
                                pending.remove(player.getUniqueId());
                                if (player.isOnline()) player.closeInventory();
                            }));
                }));
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent event) {
        pending.remove(event.getPlayer().getUniqueId());
    }

    private static boolean removeEmeralds(Player player, int amount) {
        int total = 0;
        for (ItemStack item : player.getInventory().getStorageContents())
            if (item != null && item.getType() == Material.EMERALD) total += item.getAmount();
        if (total < amount) return false;

        int remaining = amount;
        for (int i = 0; i < player.getInventory().getStorageContents().length && remaining > 0; i++) {
            ItemStack item = player.getInventory().getItem(i);
            if (item == null || item.getType() != Material.EMERALD) continue;
            int taken = Math.min(remaining, item.getAmount());
            item.setAmount(item.getAmount() - taken);
            remaining -= taken;
        }
        return remaining == 0;
    }

    private static void refundEmeralds(Player player, Location fallbackLocation) {
        ItemStack refund = new ItemStack(Material.EMERALD, PRICE_EMERALDS);
        if (!player.isOnline()) {
            fallbackLocation.getWorld().dropItemNaturally(fallbackLocation, refund);
            return;
        }
        var overflow = player.getInventory().addItem(refund);
        for (ItemStack item : overflow.values())
            player.getWorld().dropItemNaturally(player.getLocation(), item);
    }
}
