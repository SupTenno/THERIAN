package net.therian.core.skills;

import net.therian.core.profile.ProfileService;
import org.bukkit.Bukkit;
import org.bukkit.entity.Player;
import org.bukkit.inventory.ItemStack;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.plugin.Plugin;
import org.bukkit.scheduler.BukkitScheduler;

import java.util.List;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionException;
import java.util.function.BiConsumer;
import java.util.logging.Level;
import java.util.logging.Logger;

/**
 * Shared mentor/scroll transaction coordinator.
 *
 * Inventory access is confined to scheduled server-thread callbacks. Journal
 * and profile operations remain asynchronous. An unresolved journal record
 * blocks further training until recovery can prove a safe outcome.
 */
public final class TrainingTransactionCoordinator implements Listener {
    private final Plugin plugin;
    private final ProfileService profiles;
    private final TrainingTransactionService journal;
    private final BukkitScheduler scheduler;
    private final Logger logger;
    private final TrainingTransactionOwnership ownership = new TrainingTransactionOwnership();

    public TrainingTransactionCoordinator(
            Plugin plugin,
            ProfileService profiles,
            TrainingTransactionService journal
    ) {
        if (plugin == null || profiles == null || journal == null) {
            throw new IllegalArgumentException("plugin, profiles and journal are required");
        }
        this.plugin = plugin;
        this.profiles = profiles;
        this.journal = journal;
        this.scheduler = plugin.getServer().getScheduler();
        this.logger = plugin.getLogger();
    }

    /** Read-only inspection of unresolved journal records; no state is changed. */
    public CompletableFuture<List<TrainingTransactionRecord>> inspect(UUID playerId) {
        if (playerId == null) throw new IllegalArgumentException("playerId cannot be null");
        return journal.findUnresolved(playerId);
    }

    /** Stops new claims and recovery attempts before service executors are drained. */
    public void stopAccepting() {
        ownership.stopAccepting();
    }

    public boolean claim(UUID playerId) {
        return ownership.claim(playerId);
    }

    public void release(UUID playerId) {
        ownership.release(playerId);
    }

    public boolean isBlocked(UUID playerId) {
        return ownership.isBlocked(playerId);
    }

    public void begin(
            Player player,
            String skillId,
            TrainingTransactionRecord.Source source,
            TrainingTransactionRecord.ResourceKind resourceKind,
            int resourceAmount,
            TrainingInventoryReservation reservation,
            BiConsumer<Player, Outcome> completion
    ) {
        if (player == null || reservation == null || completion == null) {
            throw new IllegalArgumentException("player, reservation and completion are required");
        }
        UUID playerId = player.getUniqueId();
        String playerName = player.getName();
        if (!ownership.isAccepting() || !ownership.isPending(playerId)) {
            logger.warning("Rejected unclaimed training transaction for " + playerId);
            completion.accept(player, Outcome.NOT_RESERVED);
            return;
        }
        if (resourceKind != reservation.resourceKind() || resourceAmount != reservation.resourceAmount()) {
            ownership.finishTransaction(playerId, false);
            logger.severe("Training request metadata did not match its inventory reservation for " + playerId);
            completion.accept(player, Outcome.NOT_RESERVED);
            return;
        }

        TrainingTransactionRecord prepared;
        try {
            prepared = new TrainingTransactionRecord(
                    UUID.randomUUID(),
                    playerId,
                    skillId,
                    source,
                    resourceKind,
                    resourceAmount,
                    System.currentTimeMillis(),
                    TrainingTransactionRecord.CURRENT_SCHEMA_VERSION,
                    TrainingTransactionState.PREPARED,
                    reservation.beforeSnapshot(),
                    reservation.afterSnapshot(),
                    "training intent persisted before inventory reservation"
            );
        } catch (RuntimeException exception) {
            ownership.finishTransaction(playerId, false);
            logger.log(Level.SEVERE, "Could not prepare training transaction for " + playerId, exception);
            completion.accept(player, Outcome.NOT_RESERVED);
            return;
        }

        CompletableFuture<Outcome> flow = journal.create(prepared)
                .thenCompose(ignored -> onServer(playerId, player, current -> {
                    if (!reservation.matchesBefore(current.getInventory().getStorageContents())) {
                        return ReservationResult.NOT_RESERVED;
                    }
                    if (reservation.reserve(current)) return ReservationResult.RESERVED;
                    ItemStack[] currentContents = current.getInventory().getStorageContents();
                    if (reservation.matchesBefore(currentContents)) return ReservationResult.NOT_RESERVED;
                    if (reservation.matchesAfter(currentContents)) return ReservationResult.RESERVED;
                    return ReservationResult.AMBIGUOUS;
                }))
                .thenCompose(result -> {
                    if (result == ReservationResult.NOT_RESERVED) {
                        return transition(prepared, TrainingTransactionState.ABORTED,
                                "inventory changed before reservation")
                                .thenApply(ignored -> Outcome.NOT_RESERVED);
                    }
                    if (result == ReservationResult.AMBIGUOUS) {
                        return transition(prepared, TrainingTransactionState.RECOVERY_REQUIRED,
                                "inventory did not match expected post-reservation snapshot")
                                .thenApply(ignored -> Outcome.RECOVERY_REQUIRED);
                    }
                    TrainingTransactionRecord reserved = prepared.transitionTo(
                            TrainingTransactionState.RESERVED, "inventory reservation confirmed");
                    return journal.update(reserved)
                            .thenCompose(ignored -> learnOrRecover(reserved, player, playerName));
                });

        flow.whenComplete((outcome, error) -> {
            if (error != null) {
                ownership.finishTransaction(playerId, true);
                logger.log(Level.SEVERE, "Training transaction requires recovery for " + playerId
                        + " (transaction " + prepared.transactionId() + ")", unwrap(error));
                notifyOnServer(playerId, player, completion, Outcome.RECOVERY_REQUIRED);
                scheduleRecovery(playerId);
                return;
            }
            ownership.finishTransaction(playerId, outcome == Outcome.RECOVERY_REQUIRED);
            notifyOnServer(playerId, player, completion, outcome);
        });
    }

    private CompletableFuture<Outcome> learnOrRecover(
            TrainingTransactionRecord reserved,
            Player expectedPlayer,
            String playerName
    ) {
        return profiles.learnSkill(reserved.playerId(), playerName, reserved.skillId())
                .handle((profile, error) -> error == null
                        ? CompletableFuture.completedFuture(profile)
                        : profiles.readPersisted(reserved.playerId(), playerName))
                .thenCompose(persistedFuture -> persistedFuture.handle((persisted, verifyError) -> {
                    if (verifyError != null) return null;
                    return persisted;
                }))
                .thenCompose(persisted -> {
                    if (persisted == null) {
                        return transition(reserved, TrainingTransactionState.RECOVERY_REQUIRED,
                                "could not verify persisted profile after training save")
                                .thenApply(ignored -> Outcome.RECOVERY_REQUIRED);
                    }
                    if (persisted.learnedSkills().contains(reserved.skillId())) {
                        return commitProfile(reserved);
                    }
                    TrainingTransactionRecord refundPending = reserved.transitionTo(
                            TrainingTransactionState.REFUND_PENDING,
                            "persisted profile confirms skill was not learned");
                    return journal.update(refundPending)
                            .thenCompose(ignored -> restoreReservation(refundPending, expectedPlayer));
                });
    }

    private CompletableFuture<Outcome> commitProfile(TrainingTransactionRecord record) {
        TrainingTransactionRecord committed = record.transitionTo(
                TrainingTransactionState.PROFILE_COMMITTED, "persisted profile contains learned skill");
        return journal.update(committed)
                .thenCompose(ignored -> {
                    TrainingTransactionRecord settled = committed.transitionTo(
                            TrainingTransactionState.SETTLED, "profile commit and resource settlement confirmed");
                    return journal.update(settled);
                })
                .thenApply(ignored -> Outcome.LEARNED);
    }

    private CompletableFuture<Outcome> restoreReservation(
            TrainingTransactionRecord refundPending,
            Player expectedPlayer
    ) {
        UUID playerId = refundPending.playerId();
        return onServer(playerId, expectedPlayer, current -> {
            if (TrainingInventoryReservation.matchesEncoded(
                    refundPending.beforeSnapshot(), current.getInventory().getStorageContents())) {
                return RestoreResult.ALREADY_RESTORED;
            }
            if (!TrainingInventoryReservation.matchesEncoded(
                    refundPending.afterSnapshot(), current.getInventory().getStorageContents())) {
                return RestoreResult.AMBIGUOUS;
            }
            TrainingInventoryReservation.restoreEncoded(
                    refundPending.beforeSnapshot(), current.getInventory());
            return TrainingInventoryReservation.matchesEncoded(
                    refundPending.beforeSnapshot(), current.getInventory().getStorageContents())
                    ? RestoreResult.RESTORED
                    : RestoreResult.AMBIGUOUS;
        }).thenCompose(result -> {
            if (result == RestoreResult.AMBIGUOUS) {
                return transition(refundPending, TrainingTransactionState.RECOVERY_REQUIRED,
                        "inventory no longer matches either recorded reservation snapshot")
                        .thenApply(ignored -> Outcome.RECOVERY_REQUIRED);
            }
            return transition(refundPending, TrainingTransactionState.ABORTED,
                    result == RestoreResult.ALREADY_RESTORED
                            ? "refund was already applied before recovery"
                            : "reserved inventory slots restored and verified")
                    .thenApply(ignored -> Outcome.REFUNDED);
        });
    }

    @EventHandler
    public void onPlayerJoin(PlayerJoinEvent event) {
        recover(event.getPlayer());
    }

    public void recover(Player player) {
        if (player == null || !ownership.isAccepting()) return;
        UUID playerId = player.getUniqueId();
        // A live transaction owns this player's journal record until its flow
        // finishes. Recovery must not inspect or mutate the same record in parallel.
        if (!ownership.beginRecovery(playerId)) return;
        String playerName = player.getName();
        journal.findUnresolved(playerId)
                .thenCompose(records -> recoverRecords(player, playerName, records))
                .thenCompose(ignored -> journal.findUnresolved(playerId))
                .whenComplete((remaining, error) -> {
                    if (error != null) {
                        ownership.finishRecovery(playerId, false);
                        retryRecoveryForReplacementSession(playerId, player);
                        logger.log(Level.SEVERE, "Could not recover training transactions for " + playerId,
                                unwrap(error));
                        notifyRecovery(playerId, player, "Не удалось восстановить обучение. Обратитесь к администрации.");
                        return;
                    }
                    if (remaining.isEmpty()) {
                        ownership.finishRecovery(playerId, true);
                        retryRecoveryForReplacementSession(playerId, player);
                        notifyRecovery(playerId, player, "Проверка незавершённого обучения завершена.");
                    } else {
                        ownership.finishRecovery(playerId, false);
                        retryRecoveryForReplacementSession(playerId, player);
                        notifyRecovery(playerId, player,
                                "Есть незавершённая операция обучения. Новое обучение временно недоступно; обратитесь к администрации.");
                    }
                });
    }

    private CompletableFuture<Void> recoverRecords(
            Player player,
            String playerName,
            List<TrainingTransactionRecord> records
    ) {
        CompletableFuture<Boolean> chain = CompletableFuture.completedFuture(true);
        for (TrainingTransactionRecord record : records) {
            chain = chain.thenCompose(canContinue -> canContinue
                    ? recoverRecord(player, playerName, record)
                    : CompletableFuture.completedFuture(false));
        }
        return chain.thenApply(ignored -> null);
    }

    private CompletableFuture<Boolean> recoverRecord(
            Player player,
            String playerName,
            TrainingTransactionRecord record
    ) {
        return switch (record.state()) {
            case PREPARED -> onServer(record.playerId(), player, current -> {
                if (TrainingTransactionReservationMatches.before(record, current)) {
                    return ReservationResult.NOT_RESERVED;
                }
                if (TrainingTransactionReservationMatches.after(record, current)) {
                    return ReservationResult.RESERVED;
                }
                return ReservationResult.AMBIGUOUS;
            }).thenCompose(result -> {
                if (result == ReservationResult.NOT_RESERVED) {
                    return transition(record, TrainingTransactionState.ABORTED,
                            "recovery found inventory unchanged before reservation").thenApply(ignored -> true);
                }
                if (result == ReservationResult.AMBIGUOUS) {
                    return transition(record, TrainingTransactionState.RECOVERY_REQUIRED,
                            "recovery inventory matches neither before nor after snapshot").thenApply(ignored -> false);
                }
                TrainingTransactionRecord reserved = record.transitionTo(
                        TrainingTransactionState.RESERVED, "recovery confirmed resource reservation");
                return journal.update(reserved).thenCompose(ignored -> resolveReserved(reserved, player, playerName));
            }).exceptionallyCompose(error -> {
                Throwable cause = unwrap(error);
                if (cause instanceof PlayerUnavailableException) {
                    return CompletableFuture.completedFuture(false);
                }
                return CompletableFuture.failedFuture(error);
            });
            case RESERVED -> resolveReserved(record, player, playerName);
            case REFUND_PENDING -> resolveRefundPending(record, player, playerName);
            case PROFILE_COMMITTED -> profiles.readPersisted(record.playerId(), playerName)
                    .thenCompose(profile -> profile.learnedSkills().contains(record.skillId())
                            ? transition(record, TrainingTransactionState.SETTLED,
                                    "recovery verified committed skill is still persisted").thenApply(ignored -> true)
                            : transition(record, TrainingTransactionState.RECOVERY_REQUIRED,
                                    "committed skill is missing from the persisted profile; automatic refund is unsafe")
                                    .thenApply(ignored -> false))
                    .exceptionallyCompose(error -> transition(record, TrainingTransactionState.RECOVERY_REQUIRED,
                            "could not verify committed skill during recovery: "
                                    + unwrap(error).getClass().getSimpleName()).thenApply(ignored -> false));
            case RECOVERY_REQUIRED -> CompletableFuture.completedFuture(false);
            case SETTLED, ABORTED -> CompletableFuture.completedFuture(true);
        };
    }

    private CompletableFuture<Boolean> resolveReserved(
            TrainingTransactionRecord record,
            Player expectedPlayer,
            String playerName
    ) {
        return profiles.readPersisted(record.playerId(), playerName)
                .thenCompose(profile -> {
                    if (profile.learnedSkills().contains(record.skillId())) {
                        return commitProfile(record).thenApply(ignored -> true);
                    }
                    TrainingTransactionRecord refundPending = record.transitionTo(
                            TrainingTransactionState.REFUND_PENDING,
                            "recovery verified profile does not contain learned skill");
                    return journal.update(refundPending)
                            .thenCompose(ignored -> restoreReservation(refundPending, expectedPlayer))
                            .thenApply(outcome -> outcome != Outcome.RECOVERY_REQUIRED);
                })
                .exceptionallyCompose(error -> {
                    Throwable cause = unwrap(error);
                    if (cause instanceof PlayerUnavailableException) {
                        return CompletableFuture.completedFuture(false);
                    }
                    return transition(record, TrainingTransactionState.RECOVERY_REQUIRED,
                            "profile verification or inventory reconciliation failed during recovery: "
                                    + cause.getClass().getSimpleName())
                            .thenApply(ignored -> false);
                });
    }

    private CompletableFuture<Boolean> resolveRefundPending(
            TrainingTransactionRecord record,
            Player expectedPlayer,
            String playerName
    ) {
        return profiles.readPersisted(record.playerId(), playerName)
                .thenCompose(profile -> {
                    if (profile.learnedSkills().contains(record.skillId())) {
                        return transition(record, TrainingTransactionState.RECOVERY_REQUIRED,
                                "profile contains skill while transaction is awaiting refund")
                                .thenApply(ignored -> false);
                    }
                    return restoreReservation(record, expectedPlayer)
                            .thenApply(outcome -> outcome != Outcome.RECOVERY_REQUIRED);
                })
                .exceptionallyCompose(error -> {
                    Throwable cause = unwrap(error);
                    if (cause instanceof PlayerUnavailableException) {
                        return CompletableFuture.completedFuture(false);
                    }
                    return transition(record, TrainingTransactionState.RECOVERY_REQUIRED,
                            "profile verification or refund reconciliation failed: "
                                    + cause.getClass().getSimpleName())
                            .thenApply(ignored -> false);
                });
    }

    private CompletableFuture<Void> transition(
            TrainingTransactionRecord record,
            TrainingTransactionState next,
            String reason
    ) {
        return journal.update(record.transitionTo(next, reason));
    }

    private <T> CompletableFuture<T> onServer(
            UUID playerId,
            Player expectedPlayer,
            java.util.function.Function<Player, T> operation
    ) {
        CompletableFuture<T> future = new CompletableFuture<>();
        try {
            scheduler.runTask(plugin, () -> {
                Player current = Bukkit.getPlayer(playerId);
                if (current == null || current != expectedPlayer) {
                    future.completeExceptionally(new PlayerUnavailableException());
                    return;
                }
                try {
                    future.complete(operation.apply(current));
                } catch (Throwable exception) {
                    future.completeExceptionally(exception);
                }
            });
        } catch (RuntimeException exception) {
            future.completeExceptionally(exception);
        }
        return future;
    }

    private void notifyOnServer(
            UUID playerId,
            Player expectedPlayer,
            BiConsumer<Player, Outcome> completion,
            Outcome outcome
    ) {
        try {
            scheduler.runTask(plugin, () -> {
                Player current = Bukkit.getPlayer(playerId);
                if (current == expectedPlayer) completion.accept(current, outcome);
            });
        } catch (RuntimeException exception) {
            logger.log(Level.SEVERE, "Could not schedule training completion for " + playerId, exception);
        }
    }

    /**
     * A reconnect can arrive while the previous session still owns recovery.
     * Once that attempt releases ownership, retry against the replacement Player
     * instance so its inventory is checked rather than silently skipping recovery.
     */
    private void retryRecoveryForReplacementSession(UUID playerId, Player expectedPlayer) {
        try {
            scheduler.runTask(plugin, () -> {
                Player current = Bukkit.getPlayer(playerId);
                if (current != null && current != expectedPlayer) recover(current);
            });
        } catch (RuntimeException exception) {
            logger.log(Level.WARNING, "Could not retry training recovery after reconnect for " + playerId,
                    exception);
        }
    }

    private void scheduleRecovery(UUID playerId) {
        try {
            scheduler.runTask(plugin, () -> {
                Player current = Bukkit.getPlayer(playerId);
                if (current != null) recover(current);
            });
        } catch (RuntimeException exception) {
            logger.log(Level.WARNING, "Could not schedule training recovery for " + playerId, exception);
        }
    }

    private void notifyRecovery(UUID playerId, Player expectedPlayer, String message) {
        try {
            scheduler.runTask(plugin, () -> {
                Player current = Bukkit.getPlayer(playerId);
                if (current == expectedPlayer) current.sendMessage(message);
            });
        } catch (RuntimeException exception) {
            logger.log(Level.WARNING, "Could not schedule recovery notification for " + playerId, exception);
        }
    }

    private static Throwable unwrap(Throwable error) {
        Throwable current = error;
        while ((current instanceof CompletionException || current instanceof java.util.concurrent.ExecutionException)
                && current.getCause() != null) {
            current = current.getCause();
        }
        return current;
    }

    private static final class PlayerUnavailableException extends RuntimeException {
        private PlayerUnavailableException() {
            super("Player is no longer online");
        }
    }

    private enum ReservationResult {
        RESERVED,
        NOT_RESERVED,
        AMBIGUOUS
    }

    private enum RestoreResult {
        RESTORED,
        ALREADY_RESTORED,
        AMBIGUOUS
    }

    public enum Outcome {
        LEARNED,
        REFUNDED,
        NOT_RESERVED,
        RECOVERY_REQUIRED
    }

    /**
     * Keeps recovery snapshot interpretation in one place without exposing
     * Bukkit objects to the journal or storage worker.
     */
    private static final class TrainingTransactionReservationMatches {
        private static boolean before(TrainingTransactionRecord record, Player player) {
            return TrainingInventoryReservation.matchesEncoded(
                    record.beforeSnapshot(), player.getInventory().getStorageContents());
        }

        private static boolean after(TrainingTransactionRecord record, Player player) {
            return TrainingInventoryReservation.matchesEncoded(
                    record.afterSnapshot(), player.getInventory().getStorageContents());
        }
    }
}
