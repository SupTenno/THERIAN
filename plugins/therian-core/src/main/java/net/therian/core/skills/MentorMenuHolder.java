package net.therian.core.skills;

import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.InventoryHolder;

import java.util.HashMap;
import java.util.Map;

public final class MentorMenuHolder implements InventoryHolder {
    private final TrainingDiscipline discipline;
    private final int page;
    private final int pageCount;
    private final Map<Integer, String> skillSlots = new HashMap<>();
    private Inventory inventory;

    public MentorMenuHolder(TrainingDiscipline discipline, int page, int pageCount) {
        this.discipline = discipline;
        this.page = page;
        this.pageCount = pageCount;
    }

    public TrainingDiscipline discipline() { return discipline; }
    public int page() { return page; }
    public int pageCount() { return pageCount; }
    public void bind(Inventory inventory) { this.inventory = inventory; }
    public void add(int slot, String skillId) { skillSlots.put(slot, skillId); }
    public String skillAt(int slot) { return skillSlots.get(slot); }

    @Override
    public Inventory getInventory() { return inventory; }
}
