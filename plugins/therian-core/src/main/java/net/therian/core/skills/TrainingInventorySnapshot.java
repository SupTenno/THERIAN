package net.therian.core.skills;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;

/**
 * Immutable snapshot of selected player storage slots.
 *
 * The item payload is the Paper ItemStack NBT-array serialization encoded as
 * Base64. This class is Bukkit-free; capture and deserialization belong in the
 * Paper adapter and must run on the server thread.
 */
public record TrainingInventorySnapshot(List<Integer> slots, String serializedItemsBase64) {
    private static final int FORMAT_VERSION = 1;
    private static final int MAX_SLOTS = 256;
    private static final int MAX_SERIALIZED_BYTES = 4 * 1024 * 1024;
    private static final int MAX_ITEM_BASE64_CHARS = ((MAX_SERIALIZED_BYTES + 2) / 3) * 4;
    private static final int MAX_SNAPSHOT_BASE64_CHARS = MAX_ITEM_BASE64_CHARS + 2_048;

    public TrainingInventorySnapshot {
        if (slots == null || slots.isEmpty() || slots.size() > MAX_SLOTS) {
            throw new IllegalArgumentException("Snapshot must contain between 1 and " + MAX_SLOTS + " slots");
        }
        List<Integer> copiedSlots = new ArrayList<>(slots);
        int previous = -1;
        for (Integer slot : copiedSlots) {
            if (slot == null || slot < 0 || slot <= previous) {
                throw new IllegalArgumentException("Snapshot slots must be unique, non-negative and sorted");
            }
            previous = slot;
        }
        slots = List.copyOf(copiedSlots);
        if (serializedItemsBase64 == null || serializedItemsBase64.isBlank()) {
            throw new IllegalArgumentException("Serialized item data is required");
        }
        if (serializedItemsBase64.length() > MAX_ITEM_BASE64_CHARS) {
            throw new IllegalArgumentException("Serialized item data is too large");
        }
        byte[] bytes;
        try {
            bytes = Base64.getDecoder().decode(serializedItemsBase64);
        } catch (IllegalArgumentException exception) {
            throw new IllegalArgumentException("Serialized item data is not valid Base64", exception);
        }
        if (bytes.length == 0 || bytes.length > MAX_SERIALIZED_BYTES) {
            throw new IllegalArgumentException("Serialized item data has an invalid size");
        }
    }

    public static TrainingInventorySnapshot of(List<Integer> slots, byte[] serializedItems) {
        if (serializedItems == null) throw new IllegalArgumentException("serializedItems cannot be null");
        return new TrainingInventorySnapshot(slots, Base64.getEncoder().encodeToString(serializedItems));
    }

    public byte[] serializedItems() {
        return Base64.getDecoder().decode(serializedItemsBase64);
    }

    public boolean matchesSerializedItems(byte[] currentItems) {
        return currentItems != null && java.util.Arrays.equals(serializedItems(), currentItems);
    }

    /**
     * Encodes the slot list and Paper item-array bytes into a versioned,
     * self-contained string suitable for TrainingTransactionRecord.
     */
    public String encode() {
        byte[] itemBytes = serializedItems();
        try {
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            try (DataOutputStream output = new DataOutputStream(bytes)) {
                output.writeInt(FORMAT_VERSION);
                output.writeInt(slots.size());
                for (int slot : slots) output.writeInt(slot);
                output.writeInt(itemBytes.length);
                output.write(itemBytes);
            }
            return Base64.getEncoder().encodeToString(bytes.toByteArray());
        } catch (IOException exception) {
            throw new IllegalStateException("Could not encode inventory snapshot", exception);
        }
    }

    public static TrainingInventorySnapshot decode(String encoded) {
        if (encoded == null || encoded.isBlank()) {
            throw new IllegalArgumentException("Encoded inventory snapshot is required");
        }
        if (encoded.length() > MAX_SNAPSHOT_BASE64_CHARS) {
            throw new IllegalArgumentException("Encoded inventory snapshot is too large");
        }
        try {
            byte[] bytes = Base64.getDecoder().decode(encoded);
            try (DataInputStream input = new DataInputStream(new ByteArrayInputStream(bytes))) {
                int version = input.readInt();
                if (version != FORMAT_VERSION) {
                    throw new IllegalArgumentException("Unsupported inventory snapshot format: " + version);
                }
                int count = input.readInt();
                if (count < 1 || count > MAX_SLOTS) {
                    throw new IllegalArgumentException("Invalid inventory snapshot slot count: " + count);
                }
                List<Integer> slots = new ArrayList<>(count);
                int previous = -1;
                for (int index = 0; index < count; index++) {
                    int slot = input.readInt();
                    if (slot < 0 || slot <= previous) {
                        throw new IllegalArgumentException("Inventory snapshot slots are invalid or unsorted");
                    }
                    slots.add(slot);
                    previous = slot;
                }
                int itemLength = input.readInt();
                if (itemLength < 1 || itemLength > MAX_SERIALIZED_BYTES || itemLength > input.available()) {
                    throw new IllegalArgumentException("Invalid inventory snapshot item-data length: " + itemLength);
                }
                byte[] itemBytes = input.readNBytes(itemLength);
                if (itemBytes.length != itemLength || input.available() != 0) {
                    throw new IllegalArgumentException("Inventory snapshot is truncated or contains trailing data");
                }
                return of(slots, itemBytes);
            }
        } catch (IOException | IllegalArgumentException exception) {
            if (exception instanceof IllegalArgumentException illegal) throw illegal;
            throw new IllegalArgumentException("Could not decode inventory snapshot", exception);
        }
    }
}
