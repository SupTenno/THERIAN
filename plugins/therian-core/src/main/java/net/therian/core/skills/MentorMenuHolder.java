package net.therian.core.skills;

import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.InventoryHolder;

import java.util.HashMap;
import java.util.Map;
import java.util.Objects;

public final class MentorMenuHolder implements InventoryHolder {
    private final TrainingDiscipline discipline;
    private final int pageIndex;
    private final int pageCount;
    private final Map<Integer, String> skillSlots = new HashMap<>();
    private Inventory inventory;

    public MentorMenuHolder(TrainingDiscipline discipline) {
        this(discipline, 0, 1);
    }

    public MentorMenuHolder(TrainingDiscipline discipline, int pageIndex, int pageCount) {
        this.discipline = Objects.requireNonNull(discipline, "discipline");
        if (pageCount < 1 || pageIndex < 0 || pageIndex >= pageCount) {
            throw new IllegalArgumentException("Invalid mentor menu page");
        }
        this.pageIndex = pageIndex;
        this.pageCount = pageCount;
    }

    public TrainingDiscipline discipline() {
        return discipline;
    }

    public int pageIndex() {
        return pageIndex;
    }

    public int pageCount() {
        return pageCount;
    }

    public void bind(Inventory inventory) {
        this.inventory = Objects.requireNonNull(inventory, "inventory");
    }

    public void add(int slot, String skillId) {
        if (slot < 0 || skillId == null || skillId.isBlank()) {
            throw new IllegalArgumentException("Mentor skill slot and ID are required");
        }
        skillSlots.put(slot, skillId);
    }

    public String skillAt(int slot) {
        return skillSlots.get(slot);
    }

    @Override
    public Inventory getInventory() {
        return inventory;
    }
}
