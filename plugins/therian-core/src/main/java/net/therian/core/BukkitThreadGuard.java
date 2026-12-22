package net.therian.core;

import org.bukkit.Bukkit;

/** Shared guard for public services that access Paper players, entities or inventories. */
public final class BukkitThreadGuard {
    private BukkitThreadGuard() {
    }

    public static void requirePrimaryThread(String operation) {
        if (operation == null || operation.isBlank()) {
            throw new IllegalArgumentException("Operation name cannot be blank");
        }
        if (!Bukkit.isPrimaryThread()) {
            throw new IllegalStateException(
                    operation + " must be called on the Paper server thread");
        }
    }

    static void requirePrimaryThread(boolean primaryThread, String operation) {
        if (!primaryThread) {
            throw new IllegalStateException(
                    operation + " must be called on the Paper server thread");
        }
    }
}
