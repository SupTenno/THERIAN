package net.therian.core.skills;

import java.util.HashSet;
import java.util.Set;
import java.util.UUID;

/** Atomically arbitrates live training transactions against journal recovery. */
final class TrainingTransactionOwnership {
    private final Set<UUID> pending = new HashSet<>();
    private final Set<UUID> recoveryBlocked = new HashSet<>();
    private final Set<UUID> recovering = new HashSet<>();
    private boolean accepting = true;

    synchronized void stopAccepting() {
        accepting = false;
    }

    synchronized boolean isAccepting() {
        return accepting;
    }

    synchronized boolean claim(UUID playerId) {
        return accepting && playerId != null && !recoveryBlocked.contains(playerId)
                && !recovering.contains(playerId) && pending.add(playerId);
    }

    synchronized void release(UUID playerId) {
        if (playerId != null) pending.remove(playerId);
    }

    synchronized boolean isBlocked(UUID playerId) {
        return playerId == null || pending.contains(playerId) || recoveryBlocked.contains(playerId)
                || recovering.contains(playerId);
    }

    synchronized boolean isPending(UUID playerId) {
        return playerId != null && pending.contains(playerId);
    }

    synchronized boolean beginRecovery(UUID playerId) {
        if (!accepting || playerId == null || pending.contains(playerId) || !recovering.add(playerId)) return false;
        recoveryBlocked.add(playerId);
        return true;
    }

    synchronized void finishTransaction(UUID playerId, boolean recoveryRequired) {
        if (playerId == null) return;
        if (recoveryRequired) recoveryBlocked.add(playerId);
        pending.remove(playerId);
    }

    synchronized void finishRecovery(UUID playerId, boolean resolved) {
        if (playerId == null) return;
        recovering.remove(playerId);
        if (resolved) recoveryBlocked.remove(playerId);
        else recoveryBlocked.add(playerId);
    }
}
