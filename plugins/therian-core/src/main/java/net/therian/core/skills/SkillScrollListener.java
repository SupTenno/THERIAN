package net.therian.core.skills;

import net.kyori.adventure.text.Component;
import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.plugin.Plugin;

import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

public final class SkillScrollListener implements Listener {
    private final Plugin plugin;
    private final ProfileService profiles;
    private final SkillRegistry registry;
    private final SkillScrollFactory scrolls;
    private final Set<UUID> pending = ConcurrentHashMap.newKeySet();

    public SkillScrollListener(Plugin plugin, ProfileService profiles, SkillRegistry registry, SkillScrollFactory scrolls) {
        this.plugin = plugin; this.profiles = profiles; this.registry = registry; this.scrolls = scrolls;
    }

    @EventHandler
    public void onUse(PlayerInteractEvent event) {
        if (event.getHand() != EquipmentSlot.HAND) return;
        ItemStack item = event.getItem();
        String id = scrolls.read(item);
        if (id == null) return;
        event.setCancelled(true);
        Player player = event.getPlayer();
        SkillDefinition skill = registry.get(id);
        if (skill == null || skill.source() != SkillSource.SCROLL) {
            player.sendMessage(Component.text("Неизвестный или недействительный свиток."));
            return;
        }
        if (!pending.add(player.getUniqueId())) return;
        profiles.snapshot(player.getUniqueId(), player.getName()).whenComplete((profile, error) ->
                Bukkit.getScheduler().runTask(plugin, () -> {
                    if (!player.isOnline()) { pending.remove(player.getUniqueId()); return; }
                    if (error != null || !SkillLearningRules.meetsRequirements(profile, skill, profile.learnedSkills())) {
                        player.sendMessage(Component.text("Вы не соответствуете требованиям свитка или уже знаете это умение."));
                        pending.remove(player.getUniqueId());
                        return;
                    }
                    ItemStack hand = player.getInventory().getItemInMainHand();
                    if (!id.equals(scrolls.read(hand))) { pending.remove(player.getUniqueId()); return; }
                    profiles.learnSkill(player.getUniqueId(), player.getName(), id).whenComplete((updated, saveError) ->
                            Bukkit.getScheduler().runTask(plugin, () -> {
                                if (saveError != null) {
                                    player.sendMessage(Component.text("Ошибка сохранения. Свиток не списан."));
                                    plugin.getLogger().severe("Scroll learning save failed: " + saveError.getMessage());
                                } else {
                                    ItemStack current = player.getInventory().getItemInMainHand();
                                    if (id.equals(scrolls.read(current))) {
                                        if (current.getAmount() == 1) player.getInventory().setItemInMainHand(null);
                                        else current.setAmount(current.getAmount() - 1);
                                    }
                                    player.sendMessage(Component.text("Вы изучили: " + id));
                                }
                                pending.remove(player.getUniqueId());
                            }));
                }));
    }
}
