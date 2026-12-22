package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.util.Base64;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

class TrainingInventorySnapshotTest {
    @Test
    void encodesAndDecodesSlotsAndSerializedItems() {
        byte[] itemData = new byte[]{1, 2, 3, 4, 5};
        TrainingInventorySnapshot snapshot = TrainingInventorySnapshot.of(List.of(2, 7, 9), itemData);

        TrainingInventorySnapshot decoded = TrainingInventorySnapshot.decode(snapshot.encode());

        assertEquals(snapshot, decoded);
        assertTrue(decoded.matchesSerializedItems(itemData));
        assertFalse(decoded.matchesSerializedItems(new byte[]{1, 2, 3}));
    }

    @Test
    void copiesSlotListAndSerializedBytesIntoImmutableValues() {
        var slots = new java.util.ArrayList<>(List.of(1, 4));
        byte[] itemData = new byte[]{9, 8, 7};
        TrainingInventorySnapshot snapshot = TrainingInventorySnapshot.of(slots, itemData);

        slots.set(0, 3);
        itemData[0] = 0;

        assertEquals(List.of(1, 4), snapshot.slots());
        assertTrue(snapshot.matchesSerializedItems(new byte[]{9, 8, 7}));
        assertThrows(UnsupportedOperationException.class, () -> snapshot.slots().add(5));
    }

    @Test
    void rejectsEmptyDuplicateUnsortedAndNegativeSlotSets() {
        assertThrows(IllegalArgumentException.class,
                () -> TrainingInventorySnapshot.of(List.of(), new byte[]{1}));
        assertThrows(IllegalArgumentException.class,
                () -> TrainingInventorySnapshot.of(List.of(2, 2), new byte[]{1}));
        assertThrows(IllegalArgumentException.class,
                () -> TrainingInventorySnapshot.of(List.of(3, 1), new byte[]{1}));
        assertThrows(IllegalArgumentException.class,
                () -> TrainingInventorySnapshot.of(List.of(-1), new byte[]{1}));
        var nullSlot = new java.util.ArrayList<Integer>();
        nullSlot.add(null);
        assertThrows(IllegalArgumentException.class,
                () -> TrainingInventorySnapshot.of(nullSlot, new byte[]{1}));
        assertThrows(IllegalArgumentException.class,
                () -> TrainingInventorySnapshot.of(List.of(1), new byte[0]));
    }

    @Test
    void rejectsUnknownVersionTruncatedAndTrailingData() throws IOException {
        byte[] unknownVersion = encoded(2, new int[]{1}, new byte[]{7});
        assertThrows(IllegalArgumentException.class,
                () -> TrainingInventorySnapshot.decode(Base64.getEncoder().encodeToString(unknownVersion)));

        byte[] trailing = encoded(1, new int[]{1}, new byte[]{7, 8});
        byte[] withTrailing = java.util.Arrays.copyOf(trailing, trailing.length + 1);
        withTrailing[withTrailing.length - 1] = 42;
        assertThrows(IllegalArgumentException.class,
                () -> TrainingInventorySnapshot.decode(Base64.getEncoder().encodeToString(withTrailing)));

        byte[] truncated = java.util.Arrays.copyOf(trailing, trailing.length - 1);
        assertThrows(IllegalArgumentException.class,
                () -> TrainingInventorySnapshot.decode(Base64.getEncoder().encodeToString(truncated)));
    }

    private static byte[] encoded(int version, int[] slots, byte[] items) throws IOException {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        try (DataOutputStream output = new DataOutputStream(bytes)) {
            output.writeInt(version);
            output.writeInt(slots.length);
            for (int slot : slots) output.writeInt(slot);
            output.writeInt(items.length);
            output.write(items);
        }
        return bytes.toByteArray();
    }
}
