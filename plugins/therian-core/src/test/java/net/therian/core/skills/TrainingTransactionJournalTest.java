package net.therian.core.skills;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class TrainingTransactionJournalTest {
    @TempDir
    Path directory;

    @Test
    void createsLoadsAndAdvancesTransactionAtomically() throws IOException {
        TrainingTransactionJournal journal = new TrainingTransactionJournal(directory);
        TrainingTransactionRecord prepared = record(UUID.randomUUID(), UUID.randomUUID(), 100L);

        journal.create(prepared);

        assertEquals(Optional.of(prepared), journal.load(prepared.playerId(), prepared.transactionId()));
        assertThrows(IOException.class, () -> journal.create(prepared));

        TrainingTransactionRecord reserved =
                prepared.transitionTo(TrainingTransactionState.RESERVED, "resource reservation confirmed");
        journal.update(reserved);
        assertEquals(Optional.of(reserved), journal.load(prepared.playerId(), prepared.transactionId()));

        TrainingTransactionRecord committed =
                reserved.transitionTo(TrainingTransactionState.PROFILE_COMMITTED, "profile save confirmed");
        journal.update(committed);
        TrainingTransactionRecord settled =
                committed.transitionTo(TrainingTransactionState.SETTLED, "transaction settled");
        journal.update(settled);

        assertEquals(Optional.of(settled), journal.load(prepared.playerId(), prepared.transactionId()));
        assertTrue(journal.findUnresolved(prepared.playerId()).isEmpty());
    }

    @Test
    void createsJournalRootAndPlayerDirectoryForFirstTransaction() throws IOException {
        Path newJournalRoot = directory.resolve("training-transactions");
        TrainingTransactionJournal journal = new TrainingTransactionJournal(newJournalRoot);
        TrainingTransactionRecord prepared = record(UUID.randomUUID(), UUID.randomUUID(), 100L);

        journal.create(prepared);

        assertTrue(Files.isDirectory(newJournalRoot));
        assertTrue(Files.isDirectory(newJournalRoot.resolve(prepared.playerId().toString())));
        assertEquals(Optional.of(prepared), journal.load(prepared.playerId(), prepared.transactionId()));
    }

    @Test
    void journalTransitionsSurviveReopeningTheJournalInstance() throws IOException {
        UUID playerId = UUID.randomUUID();
        TrainingTransactionRecord prepared = record(UUID.randomUUID(), playerId, 100L);

        new TrainingTransactionJournal(directory).create(prepared);
        TrainingTransactionJournal afterCreate = new TrainingTransactionJournal(directory);
        assertEquals(Optional.of(prepared), afterCreate.load(playerId, prepared.transactionId()));

        TrainingTransactionRecord reserved = prepared.transitionTo(
                TrainingTransactionState.RESERVED, "resource reservation confirmed");
        afterCreate.update(reserved);
        TrainingTransactionJournal afterUpdate = new TrainingTransactionJournal(directory);
        assertEquals(Optional.of(reserved), afterUpdate.load(playerId, prepared.transactionId()));

        TrainingTransactionRecord refundPending = reserved.transitionTo(
                TrainingTransactionState.REFUND_PENDING, "profile confirms skill absent");
        afterUpdate.update(refundPending);
        TrainingTransactionJournal afterRefundPending = new TrainingTransactionJournal(directory);
        assertEquals(Optional.of(refundPending),
                afterRefundPending.load(playerId, prepared.transactionId()));
        assertEquals(List.of(refundPending), afterRefundPending.findUnresolved(playerId));
    }

    @Test
    void persistsRefundPendingAndOnlySettlesAfterVerifiedAbort() throws IOException {
        TrainingTransactionJournal journal = new TrainingTransactionJournal(directory);
        TrainingTransactionRecord prepared = record(UUID.randomUUID(), UUID.randomUUID(), 100L);
        journal.create(prepared);

        TrainingTransactionRecord reserved = prepared.transitionTo(
                TrainingTransactionState.RESERVED, "resource reserved");
        journal.update(reserved);
        TrainingTransactionRecord refundPending = reserved.transitionTo(
                TrainingTransactionState.REFUND_PENDING, "profile confirms skill absent");
        journal.update(refundPending);
        assertEquals(Optional.of(refundPending), journal.load(prepared.playerId(), prepared.transactionId()));
        assertEquals(List.of(refundPending), journal.findUnresolved(prepared.playerId()));

        TrainingTransactionRecord aborted = refundPending.transitionTo(
                TrainingTransactionState.ABORTED, "before snapshot restored and verified");
        journal.update(aborted);

        assertEquals(Optional.of(aborted), journal.load(prepared.playerId(), prepared.transactionId()));
        assertTrue(journal.findUnresolved(prepared.playerId()).isEmpty());
    }

    @Test
    void refusesInvalidTransitionsAndChangesToReservationEvidence() throws IOException {
        TrainingTransactionJournal journal = new TrainingTransactionJournal(directory);
        TrainingTransactionRecord prepared = record(UUID.randomUUID(), UUID.randomUUID(), 100L);
        journal.create(prepared);

        TrainingTransactionRecord skipped = prepared.transitionTo(
                TrainingTransactionState.RESERVED, "reserved");
        TrainingTransactionRecord invalid = skipped.transitionTo(
                TrainingTransactionState.PROFILE_COMMITTED, "committed")
                .transitionTo(TrainingTransactionState.SETTLED, "settled");
        assertThrows(IOException.class, () -> journal.update(invalid));

        TrainingTransactionRecord reserved =
                prepared.transitionTo(TrainingTransactionState.RESERVED, "reserved");
        TrainingTransactionRecord altered = new TrainingTransactionRecord(
                reserved.transactionId(),
                reserved.playerId(),
                reserved.skillId(),
                reserved.source(),
                reserved.resourceKind(),
                reserved.resourceAmount() + 1,
                reserved.createdAtEpochMillis(),
                reserved.schemaVersion(),
                reserved.state(),
                reserved.beforeSnapshot(),
                reserved.afterSnapshot(),
                "tampered reservation"
        );
        assertThrows(IOException.class, () -> journal.update(altered));
        assertEquals(Optional.of(prepared), journal.load(prepared.playerId(), prepared.transactionId()));
    }

    @Test
    void keepsRecoveryRequiredRecordsUnresolvedAndSortsByCreationTime() throws IOException {
        TrainingTransactionJournal journal = new TrainingTransactionJournal(directory);
        UUID playerId = UUID.randomUUID();
        TrainingTransactionRecord later = record(UUID.randomUUID(), playerId, 200L);
        TrainingTransactionRecord earlier = record(UUID.randomUUID(), playerId, 100L);
        TrainingTransactionRecord otherPlayer = record(UUID.randomUUID(), UUID.randomUUID(), 50L);
        journal.create(later);
        journal.create(earlier);
        journal.create(otherPlayer);

        TrainingTransactionRecord recovery = earlier.transitionTo(
                TrainingTransactionState.RECOVERY_REQUIRED, "inventory evidence differs");
        journal.update(recovery);

        List<TrainingTransactionRecord> unresolved = journal.findUnresolved(playerId);
        assertEquals(List.of(recovery, later), unresolved);
        assertTrue(recovery.isUnresolved());
    }

    @Test
    void recoveryScanDoesNotReadAnotherPlayersJournalFiles() throws IOException {
        TrainingTransactionJournal journal = new TrainingTransactionJournal(directory);
        UUID playerId = UUID.randomUUID();
        TrainingTransactionRecord own = record(UUID.randomUUID(), playerId, 100L);
        TrainingTransactionRecord other = record(UUID.randomUUID(), UUID.randomUUID(), 50L);
        journal.create(own);
        journal.create(other);

        Path otherFile = directory.resolve(other.playerId().toString())
                .resolve(other.transactionId() + ".training.properties");
        Files.writeString(otherFile, "schema=invalid\\n");

        assertEquals(List.of(own), journal.findUnresolved(playerId));
    }

    @Test
    void rejectsNonPreparedInitialRecordsAndUnsupportedSchemaFiles() throws IOException {
        TrainingTransactionJournal journal = new TrainingTransactionJournal(directory);
        TrainingTransactionRecord prepared = record(UUID.randomUUID(), UUID.randomUUID(), 100L);
        TrainingTransactionRecord reserved =
                prepared.transitionTo(TrainingTransactionState.RESERVED, "reserved");
        assertThrows(IllegalArgumentException.class, () -> journal.create(reserved));

        Path playerDirectory = directory.resolve(prepared.playerId().toString());
        Files.createDirectories(playerDirectory);
        Path unsupported = playerDirectory.resolve(UUID.randomUUID() + ".training.properties");
        Files.writeString(unsupported, "schema=99\n");
        assertThrows(IOException.class, () -> journal.findUnresolved(prepared.playerId()));
    }

    @Test
    void rejectsJournalFilesWhoseNamesDoNotMatchTheirTransactionIds() throws IOException {
        TrainingTransactionJournal journal = new TrainingTransactionJournal(directory);
        TrainingTransactionRecord prepared = record(UUID.randomUUID(), UUID.randomUUID(), 100L);
        journal.create(prepared);

        Path playerDirectory = directory.resolve(prepared.playerId().toString());
        Path original = playerDirectory.resolve(prepared.transactionId() + ".training.properties");
        Path renamed = playerDirectory.resolve(UUID.randomUUID() + ".training.properties");
        Files.copy(original, renamed);

        assertThrows(IOException.class, () -> journal.findUnresolved(prepared.playerId()));
    }

    @Test
    void rejectsMalformedOrMismatchedInventorySnapshotsInRecord() {
        String before = snapshot(new byte[]{1});
        String afterDifferentSlots = TrainingInventorySnapshot.of(List.of(1), new byte[]{2}).encode();

        assertThrows(IllegalArgumentException.class, () -> new TrainingTransactionRecord(
                UUID.randomUUID(),
                UUID.randomUUID(),
                "therian:shadow_bolt",
                TrainingTransactionRecord.Source.MENTOR,
                TrainingTransactionRecord.ResourceKind.EMERALD,
                5,
                100L,
                TrainingTransactionRecord.CURRENT_SCHEMA_VERSION,
                TrainingTransactionState.PREPARED,
                before,
                afterDifferentSlots,
                "different affected slots"
        ));

        assertThrows(IllegalArgumentException.class, () -> new TrainingTransactionRecord(
                UUID.randomUUID(),
                UUID.randomUUID(),
                "therian:shadow_bolt",
                TrainingTransactionRecord.Source.MENTOR,
                TrainingTransactionRecord.ResourceKind.EMERALD,
                5,
                100L,
                TrainingTransactionRecord.CURRENT_SCHEMA_VERSION,
                TrainingTransactionState.PREPARED,
                "not-a-snapshot",
                snapshot(new byte[]{2}),
                "malformed snapshot"
        ));

        assertThrows(IllegalArgumentException.class, () -> new TrainingTransactionRecord(
                UUID.randomUUID(),
                UUID.randomUUID(),
                "therian:shadow_bolt",
                TrainingTransactionRecord.Source.MENTOR,
                TrainingTransactionRecord.ResourceKind.EMERALD,
                5,
                100L,
                TrainingTransactionRecord.CURRENT_SCHEMA_VERSION,
                TrainingTransactionState.PREPARED,
                snapshot(new byte[]{1}),
                snapshot(new byte[]{1}),
                "no-op reservation"
        ));
    }

    @Test
    void rejectsMismatchedTrainingSourceAndResourceKind() {
        assertThrows(IllegalArgumentException.class, () -> new TrainingTransactionRecord(
                UUID.randomUUID(),
                UUID.randomUUID(),
                "therian:shadow_bolt",
                TrainingTransactionRecord.Source.MENTOR,
                TrainingTransactionRecord.ResourceKind.SKILL_SCROLL,
                1,
                100L,
                TrainingTransactionRecord.CURRENT_SCHEMA_VERSION,
                TrainingTransactionState.PREPARED,
                snapshot(new byte[]{1}),
                snapshot(new byte[]{2}),
                "invalid pairing"
        ));
    }

    @Test
    void rejectsSkillScrollReservationsThatConsumeMoreThanOneScroll() {
        assertThrows(IllegalArgumentException.class, () -> new TrainingTransactionRecord(
                UUID.randomUUID(),
                UUID.randomUUID(),
                "therian:shadow_bolt",
                TrainingTransactionRecord.Source.SCROLL,
                TrainingTransactionRecord.ResourceKind.SKILL_SCROLL,
                2,
                100L,
                TrainingTransactionRecord.CURRENT_SCHEMA_VERSION,
                TrainingTransactionState.PREPARED,
                snapshot(new byte[]{1}),
                snapshot(new byte[]{2}),
                "invalid scroll amount"
        ));
    }

    private static String snapshot(byte[] bytes) {
        return TrainingInventorySnapshot.of(List.of(0), bytes).encode();
    }


    @Test
    void rejectsSymlinkJournalFilesDuringLoadAndRecoveryScan() throws IOException {
        TrainingTransactionJournal journal = new TrainingTransactionJournal(directory);
        UUID playerId = UUID.randomUUID();
        TrainingTransactionRecord original = record(UUID.randomUUID(), playerId, 100L);
        journal.create(original);

        UUID aliasId = UUID.randomUUID();
        Path playerDirectory = directory.resolve(playerId.toString());
        Path originalPath = playerDirectory.resolve(original.transactionId() + ".training.properties");
        Path aliasPath = playerDirectory.resolve(aliasId + ".training.properties");
        createSymlinkOrAbort(aliasPath, originalPath);

        assertThrows(IOException.class, () -> journal.load(playerId, aliasId));
        assertThrows(IOException.class, () -> journal.findUnresolved(playerId));
    }

    @Test
    void rejectsDanglingSymlinkWhenCreatingTransaction() throws IOException {
        TrainingTransactionJournal journal = new TrainingTransactionJournal(directory);
        TrainingTransactionRecord record = record(UUID.randomUUID(), UUID.randomUUID(), 100L);
        Path playerDirectory = directory.resolve(record.playerId().toString());
        Files.createDirectories(playerDirectory);
        Path target = playerDirectory.resolve(record.transactionId() + ".training.properties");
        createSymlinkOrAbort(target, playerDirectory.resolve("missing-target.properties"));

        assertThrows(IOException.class, () -> journal.create(record));
    }

    @Test
    void rejectsSymlinkJournalDirectory() throws IOException {
        Path realDirectory = directory.resolve("real-journal");
        Files.createDirectories(realDirectory);
        Path linkedDirectory = directory.resolve("linked-journal");
        createSymlinkOrAbort(linkedDirectory, realDirectory);

        TrainingTransactionJournal journal = new TrainingTransactionJournal(linkedDirectory);
        assertThrows(IOException.class,
                () -> journal.create(record(UUID.randomUUID(), UUID.randomUUID(), 100L)));
    }

    private static void createSymlinkOrAbort(Path link, Path target) throws IOException {
        try {
            Files.createSymbolicLink(link, target);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            org.junit.jupiter.api.Assumptions.assumeTrue(false,
                    "Symbolic links are unavailable in this test environment: " + exception.getMessage());
            return;
        }
        assertTrue(Files.isSymbolicLink(link));
    }

    private static TrainingTransactionRecord record(UUID transactionId, UUID playerId, long createdAt) {
        return new TrainingTransactionRecord(
                transactionId,
                playerId,
                "therian:shadow_bolt",
                TrainingTransactionRecord.Source.MENTOR,
                TrainingTransactionRecord.ResourceKind.EMERALD,
                5,
                createdAt,
                TrainingTransactionRecord.CURRENT_SCHEMA_VERSION,
                TrainingTransactionState.PREPARED,
                snapshot(new byte[]{1}),
                snapshot(new byte[]{2}),
                "training request prepared"
        );
    }
}
