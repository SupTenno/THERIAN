package net.therian.core.ui;

import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.InventoryHolder;

import java.util.HashMap;
import java.util.Map;

public final class SkillMenuHolder implements InventoryHolder {
    private final Map<Integer, String> skillsBySlot = new HashMap<>();
    private Inventory inventory;

    public void bind(Inventory inventory) { this.inventory = inventory; }
    public void add(int slot, String skillId) { skillsBySlot.put(slot, skillId); }
    public String skillAt(int slot) { return skillsBySlot.get(slot); }
    @Override public Inventory getInventory() { return inventory; }
}
