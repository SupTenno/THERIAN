package net.therian.core.skills;

import org.bukkit.inventory.ItemStack;

import java.util.ArrayList;
import java.util.Collection;
import java.util.List;

/**
 * Paper 1.21.11 adapter for immutable training inventory snapshots.
 *
 * Capture, comparison and item deserialization must be called on the server
 * thread. Only the resulting TrainingInventorySnapshot value may be passed
 * to asynchronous journal I/O.
 */
public final class PaperInventorySnapshotAdapter {
    private PaperInventorySnapshotAdapter() {
    }

    public static TrainingInventorySnapshot capture(
            ItemStack[] storageContents,
            Collection<Integer> affectedSlots
    ) {
        List<Integer> slots = orderedSlots(affectedSlots);
        return TrainingInventorySnapshot.of(
                slots,
                ItemStack.serializeItemsAsBytes(selectItems(storageContents, slots))
        );
    }

    public static boolean matches(
            TrainingInventorySnapshot snapshot,
            ItemStack[] currentStorageContents
    ) {
        if (snapshot == null || currentStorageContents == null) return false;
        for (int slot : snapshot.slots()) {
            if (slot >= currentStorageContents.length) return false;
        }
        byte[] current = ItemStack.serializeItemsAsBytes(
                selectItems(currentStorageContents, snapshot.slots())
        );
        return snapshot.matchesSerializedItems(current);
    }

    /**
     * Applies the exact selected-slot contents represented by a snapshot.
     * Call only on the server thread and only after the caller has verified
     * that overwriting these slots is safe.
     */
    public static void apply(
            org.bukkit.inventory.PlayerInventory inventory,
            TrainingInventorySnapshot snapshot
    ) {
        if (inventory == null || snapshot == null) {
            throw new IllegalArgumentException("inventory and snapshot are required");
        }
        ItemStack[] contents = inventory.getStorageContents();
        ItemStack[] selected = deserializeItems(snapshot);
        for (int index = 0; index < snapshot.slots().size(); index++) {
            int slot = snapshot.slots().get(index);
            if (slot >= contents.length) {
                throw new IllegalArgumentException("Snapshot slot is outside current inventory: " + slot);
            }
            ItemStack item = selected[index];
            contents[slot] = item == null || item.isEmpty() ? null : item.clone();
        }
        inventory.setStorageContents(contents);
    }

    /**
     * Returns the captured items in the same order as snapshot.slots().
     * The caller is responsible for applying them only after recovery policy
     * has confirmed that an automatic restore is safe.
     */
    public static ItemStack[] deserializeItems(TrainingInventorySnapshot snapshot) {
        if (snapshot == null) throw new IllegalArgumentException("snapshot cannot be null");
        ItemStack[] items = ItemStack.deserializeItemsFromBytes(snapshot.serializedItems());
        if (items.length != snapshot.slots().size()) {
            throw new IllegalStateException("Inventory snapshot slot/item count mismatch");
        }
        return items;
    }

    private static List<Integer> orderedSlots(Collection<Integer> affectedSlots) {
        if (affectedSlots == null || affectedSlots.isEmpty()) {
            throw new IllegalArgumentException("At least one affected inventory slot is required");
        }
        List<Integer> slots = new ArrayList<>(affectedSlots);
        if (slots.stream().anyMatch(slot -> slot == null || slot < 0)) {
            throw new IllegalArgumentException("Affected inventory slots must be non-negative");
        }
        slots.sort(Integer::compareTo);
        for (int index = 1; index < slots.size(); index++) {
            if (slots.get(index).equals(slots.get(index - 1))) {
                throw new IllegalArgumentException("Duplicate affected inventory slot: " + slots.get(index));
            }
        }
        return List.copyOf(slots);
    }

    private static ItemStack[] selectItems(ItemStack[] storageContents, List<Integer> slots) {
        if (storageContents == null) throw new IllegalArgumentException("storageContents cannot be null");
        ItemStack[] selected = new ItemStack[slots.size()];
        for (int index = 0; index < slots.size(); index++) {
            int slot = slots.get(index);
            if (slot < 0 || slot >= storageContents.length) {
                throw new IllegalArgumentException("Affected slot is outside storage contents: " + slot);
            }
            ItemStack item = storageContents[slot];
            selected[index] = item == null ? null : item.clone();
        }
        return selected;
    }
}
