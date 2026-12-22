package net.therian.core.skills;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Path;
import java.time.Duration;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.CompletionException;

import static org.junit.jupiter.api.Assertions.*;

class TrainingTransactionServiceTest {
    @TempDir
    Path directory;

    @Test
    void serializesJournalOperationsAndReturnsPersistedRecords() {
        TrainingTransactionService service = new TrainingTransactionService(
                new TrainingTransactionJournal(directory));
        try {
            TrainingTransactionRecord prepared = record(UUID.randomUUID(), UUID.randomUUID());
            service.create(prepared).join();

            TrainingTransactionRecord reserved = prepared.transitionTo(
                    TrainingTransactionState.RESERVED, "resource reservation confirmed");
            service.update(reserved).join();

            assertEquals(Optional.of(reserved), service.load(prepared.playerId(), prepared.transactionId()).join());
            assertEquals(java.util.List.of(reserved), service.findUnresolved(prepared.playerId()).join());
        } finally {
            service.close();
        }
    }

    @Test
    void drainsAcceptedOperationsAndRejectsNewWorkAfterClose() {
        TrainingTransactionService service = new TrainingTransactionService(
                new TrainingTransactionJournal(directory));
        TrainingTransactionRecord prepared = record(UUID.randomUUID(), UUID.randomUUID());
        var accepted = service.create(prepared);

        service.close();
        accepted.join();
        service.close();

        assertThrows(CompletionException.class,
                () -> service.load(prepared.playerId(), prepared.transactionId()).join());
    }

    @Test
    void failedOperationDoesNotPoisonTheSerializedWorker() {
        TrainingTransactionService service = new TrainingTransactionService(
                new TrainingTransactionJournal(directory));
        try {
            TrainingTransactionRecord invalidInitial = record(UUID.randomUUID(), UUID.randomUUID())
                    .transitionTo(TrainingTransactionState.RESERVED, "invalid initial state");
            assertThrows(CompletionException.class, () -> service.create(invalidInitial).join());

            TrainingTransactionRecord valid = record(UUID.randomUUID(), UUID.randomUUID());
            service.create(valid).join();
            assertEquals(Optional.of(valid), service.load(valid.playerId(), valid.transactionId()).join());
        } finally {
            service.close();
        }
    }

    @Test
    void rejectsInvalidShutdownTimeout() {
        assertThrows(IllegalArgumentException.class, () -> new TrainingTransactionService(
                new TrainingTransactionJournal(directory), Duration.ZERO));
        assertThrows(IllegalArgumentException.class, () -> new TrainingTransactionService(
                new TrainingTransactionJournal(directory), Duration.ofSeconds(-1)));
    }

    private static TrainingTransactionRecord record(UUID transactionId, UUID playerId) {
        return new TrainingTransactionRecord(
                transactionId,
                playerId,
                "therian:shadow_bolt",
                TrainingTransactionRecord.Source.MENTOR,
                TrainingTransactionRecord.ResourceKind.EMERALD,
                5,
                100L,
                TrainingTransactionRecord.CURRENT_SCHEMA_VERSION,
                TrainingTransactionState.PREPARED,
                TrainingInventorySnapshot.of(java.util.List.of(0), new byte[]{1}).encode(),
                TrainingInventorySnapshot.of(java.util.List.of(0), new byte[]{2}).encode(),
                "training request prepared"
        );
    }
}
