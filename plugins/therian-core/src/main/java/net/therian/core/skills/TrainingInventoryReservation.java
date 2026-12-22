package net.therian.core.skills;

import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.inventory.ItemStack;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * Immutable before/after reservation plan for a bounded set of player storage
 * slots. Planning is performed on the server thread; no live ItemStack is
 * retained by the plan.
 */
public final class TrainingInventoryReservation {
    private final TrainingInventorySnapshot before;
    private final TrainingInventorySnapshot after;
    private final TrainingTransactionRecord.ResourceKind resourceKind;
    private final int resourceAmount;

    private TrainingInventoryReservation(
            TrainingInventorySnapshot before,
            TrainingInventorySnapshot after,
            TrainingTransactionRecord.ResourceKind resourceKind,
            int resourceAmount
    ) {
        if (before == null || after == null || !before.slots().equals(after.slots())) {
            throw new IllegalArgumentException("Before/after snapshots must cover the same slots");
        }
        if (resourceKind == null || resourceAmount <= 0) {
            throw new IllegalArgumentException("Resource kind and positive amount are required");
        }
        this.before = before;
        this.after = after;
        this.resourceKind = resourceKind;
        this.resourceAmount = resourceAmount;
    }

    public static TrainingInventoryReservation emeralds(ItemStack[] storageContents, int amount) {
        if (storageContents == null || amount <= 0) {
            throw new IllegalArgumentException("storageContents and positive amount are required");
        }
        ItemStack[] afterContents = cloneContents(storageContents);
        List<Integer> affected = new ArrayList<>();
        int available = 0;
        for (int slot = 0; slot < storageContents.length; slot++) {
            ItemStack item = storageContents[slot];
            if (item != null && item.getType() == Material.EMERALD) {
                available += item.getAmount();
            }
        }
        if (available < amount) return null;

        int remaining = amount;
        for (int slot = 0; slot < afterContents.length && remaining > 0; slot++) {
            ItemStack item = afterContents[slot];
            if (item == null || item.getType() != Material.EMERALD) continue;
            int taken = Math.min(remaining, item.getAmount());
            affected.add(slot);
            if (taken == item.getAmount()) afterContents[slot] = null;
            else item.setAmount(item.getAmount() - taken);
            remaining -= taken;
        }
        return create(storageContents, afterContents, affected,
                TrainingTransactionRecord.ResourceKind.EMERALD, amount);
    }

    public static TrainingInventoryReservation scroll(
            ItemStack[] storageContents,
            SkillScrollFactory scrolls,
            String skillId
    ) {
        if (storageContents == null || scrolls == null || skillId == null || skillId.isBlank()) {
            throw new IllegalArgumentException("storageContents, scrolls and skillId are required");
        }
        for (int slot = 0; slot < storageContents.length; slot++) {
            ItemStack item = storageContents[slot];
            if (!skillId.equals(scrolls.read(item))) continue;

            ItemStack[] afterContents = cloneContents(storageContents);
            ItemStack reserved = afterContents[slot];
            if (reserved.getAmount() == 1) afterContents[slot] = null;
            else reserved.setAmount(reserved.getAmount() - 1);
            return create(storageContents, afterContents, List.of(slot),
                    TrainingTransactionRecord.ResourceKind.SKILL_SCROLL, 1);
        }
        return null;
    }

    private static TrainingInventoryReservation create(
            ItemStack[] beforeContents,
            ItemStack[] afterContents,
            List<Integer> affected,
            TrainingTransactionRecord.ResourceKind resourceKind,
            int resourceAmount
    ) {
        TrainingInventorySnapshot before = PaperInventorySnapshotAdapter.capture(beforeContents, affected);
        TrainingInventorySnapshot after = PaperInventorySnapshotAdapter.capture(afterContents, affected);
        return new TrainingInventoryReservation(before, after, resourceKind, resourceAmount);
    }

    private static ItemStack[] cloneContents(ItemStack[] contents) {
        return Arrays.stream(contents)
                .map(item -> item == null ? null : item.clone())
                .toArray(ItemStack[]::new);
    }

    public List<Integer> affectedSlots() {
        return before.slots();
    }

    public TrainingTransactionRecord.ResourceKind resourceKind() {
        return resourceKind;
    }

    public int resourceAmount() {
        return resourceAmount;
    }

    public String beforeSnapshot() {
        return before.encode();
    }

    public String afterSnapshot() {
        return after.encode();
    }

    public boolean matchesBefore(ItemStack[] currentContents) {
        return PaperInventorySnapshotAdapter.matches(before, currentContents);
    }

    public boolean matchesAfter(ItemStack[] currentContents) {
        return PaperInventorySnapshotAdapter.matches(after, currentContents);
    }

    /**
     * Applies the reservation only if the affected slots still exactly match
     * the captured before-state. Returns false if the inventory changed.
     */
    public boolean reserve(Player player) {
        if (player == null) throw new IllegalArgumentException("player cannot be null");
        if (!matchesBefore(player.getInventory().getStorageContents())) return false;
        PaperInventorySnapshotAdapter.apply(player.getInventory(), after);
        return matchesAfter(player.getInventory().getStorageContents());
    }

    /**
     * Restores the exact pre-reservation slots only if the current inventory
     * still matches the recorded post-reservation state.
     */
    public boolean refund(Player player) {
        if (player == null) throw new IllegalArgumentException("player cannot be null");
        if (!matchesAfter(player.getInventory().getStorageContents())) return false;
        PaperInventorySnapshotAdapter.apply(player.getInventory(), before);
        return matchesBefore(player.getInventory().getStorageContents());
    }

    public static boolean matchesEncoded(
            String encodedSnapshot,
            ItemStack[] currentContents
    ) {
        if (encodedSnapshot == null || currentContents == null) return false;
        try {
            return PaperInventorySnapshotAdapter.matches(
                    TrainingInventorySnapshot.decode(encodedSnapshot), currentContents);
        } catch (IllegalArgumentException exception) {
            return false;
        }
    }

    public static void restoreEncoded(
            String encodedSnapshot,
            org.bukkit.inventory.PlayerInventory inventory
    ) {
        PaperInventorySnapshotAdapter.apply(inventory, TrainingInventorySnapshot.decode(encodedSnapshot));
    }
}
