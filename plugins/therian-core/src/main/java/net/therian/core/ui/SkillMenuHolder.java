package net.therian.core.ui;

import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.InventoryHolder;

import java.util.HashMap;
import java.util.Map;

public final class SkillMenuHolder implements InventoryHolder {
    private final Map<Integer, SkillEntry> skillsBySlot = new HashMap<>();
    private final int page;
    private final int pageCount;
    private Inventory inventory;

    public SkillMenuHolder(int page, int pageCount) {
        this.page = page;
        this.pageCount = pageCount;
    }

    public void bind(Inventory inventory) {
        this.inventory = inventory;
    }

    public void add(int slot, String skillId, boolean learned, boolean requirementsMet) {
        skillsBySlot.put(slot, new SkillEntry(skillId, learned, requirementsMet));
    }

    public String skillAt(int slot) {
        SkillEntry entry = skillsBySlot.get(slot);
        return entry == null ? null : entry.skillId();
    }

    public boolean isLearned(int slot) {
        SkillEntry entry = skillsBySlot.get(slot);
        return entry != null && entry.learned();
    }

    public boolean meetsRequirements(int slot) {
        SkillEntry entry = skillsBySlot.get(slot);
        return entry != null && entry.requirementsMet();
    }

    public int page() {
        return page;
    }

    public int pageCount() {
        return pageCount;
    }

    @Override
    public Inventory getInventory() {
        return inventory;
    }

    private record SkillEntry(String skillId, boolean learned, boolean requirementsMet) {}
}
