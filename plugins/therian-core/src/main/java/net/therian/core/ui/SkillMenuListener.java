package net.therian.core.ui;

import net.kyori.adventure.text.Component;
import net.therian.core.skills.SkillDefinition;
import net.therian.core.skills.SkillRegistry;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.inventory.InventoryDragEvent;

public final class SkillMenuListener implements Listener {
    private final MainMenuService mainMenus;
    private final SkillRegistry skills;
    private final SkillMenuService skillMenus;

    public SkillMenuListener(MainMenuService mainMenus, SkillRegistry skills, SkillMenuService skillMenus) {
        this.mainMenus = mainMenus;
        this.skills = skills;
        this.skillMenus = skillMenus;
    }

    @EventHandler
    public void onInventoryClick(InventoryClickEvent event) {
        if (!(event.getView().getTopInventory().getHolder(false) instanceof SkillMenuHolder holder)) return;
        event.setCancelled(true);
        if (event.getRawSlot() < 0 || event.getRawSlot() >= event.getView().getTopInventory().getSize()) return;

        if (event.getRawSlot() == 45 && event.getWhoClicked() instanceof Player player) {
            mainMenus.open(player);
            return;
        }
        if (event.getRawSlot() == 49) {
            event.getWhoClicked().closeInventory();
            return;
        }
        if (!(event.getWhoClicked() instanceof Player player)) return;
        if (event.getRawSlot() == 47 && holder.page() > 0) {
            // Rebuild from a fresh profile snapshot so the catalogue status stays current.
            skillMenus.open(player, holder.page() - 1);
            return;
        }
        if (event.getRawSlot() == 51 && holder.page() + 1 < holder.pageCount()) {
            skillMenus.open(player, holder.page() + 1);
            return;
        }
        int slot = event.getRawSlot();
        String skillId = holder.skillAt(slot);
        if (skillId == null) return;
        SkillDefinition skill = skills.get(skillId);
        if (skill == null) {
            player.sendMessage(Component.text("Это умение больше не зарегистрировано."));
            return;
        }
        if (holder.isLearned(slot)) {
            player.sendMessage(Component.text(SkillMenuService.skillName(skill.id()) + ": это умение уже изучено."));
            return;
        }
        if (!holder.meetsRequirements(slot)) {
            player.sendMessage(Component.text(SkillMenuService.skillName(skill.id())
                    + ": требования для изучения пока не выполнены. Проверьте характеристики и уровень в описании."));
            return;
        }

        String acquisition = switch (skill.source()) {
            case GUILD -> "Его можно изучить у наставника направления "
                    + SkillMenuService.disciplineName(skill.discipline()) + ".";
            case SCROLL -> "Для изучения нужен соответствующий свиток.";
            case QUEST -> "Получение этого умения через задания пока не подключено.";
        };
        player.sendMessage(Component.text(SkillMenuService.skillName(skill.id()) + ": " + acquisition));
    }

    @EventHandler
    public void onInventoryDrag(InventoryDragEvent event) {
        if (event.getView().getTopInventory().getHolder(false) instanceof SkillMenuHolder
                && event.getRawSlots().stream().anyMatch(slot -> slot < event.getView().getTopInventory().getSize())) {
            event.setCancelled(true);
        }
    }
}
