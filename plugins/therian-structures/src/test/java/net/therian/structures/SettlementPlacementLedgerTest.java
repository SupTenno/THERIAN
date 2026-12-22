package net.therian.structures;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class SettlementPlacementLedgerTest {
    private static final String PLAN_HASH = "a".repeat(64);

    @TempDir
    Path temporaryDirectory;

    @Test
    void inProgressClaimSurvivesRestartAndBlocksChangedPlan() throws Exception {
        UUID worldId = UUID.randomUUID();
        SettlementPlacementLedger first = new SettlementPlacementLedger(temporaryDirectory);
        first.begin(worldId, "village_001", PLAN_HASH);

        SettlementPlacementLedger restarted = new SettlementPlacementLedger(temporaryDirectory);
        SettlementPlacementLedger.Entry entry = restarted.find(worldId, "village_001");

        assertNotNull(entry);
        assertEquals(SettlementPlacementLedger.Status.IN_PROGRESS, entry.status());
        assertEquals(PLAN_HASH, entry.planSha256());
        assertThrows(SettlementPlacementLedger.AlreadyClaimedException.class,
                () -> restarted.begin(worldId, "village_001", "b".repeat(64)));
    }

    @Test
    void completedSiteCannotBePlacedAgain() throws Exception {
        UUID worldId = UUID.randomUUID();
        SettlementPlacementLedger ledger = new SettlementPlacementLedger(temporaryDirectory);
        ledger.begin(worldId, "capital_001", PLAN_HASH);
        ledger.complete(worldId, "capital_001", PLAN_HASH);

        assertEquals(SettlementPlacementLedger.Status.COMPLETED,
                ledger.find(worldId, "capital_001").status());
        assertThrows(SettlementPlacementLedger.AlreadyClaimedException.class,
                () -> ledger.begin(worldId, "capital_001", PLAN_HASH));
    }

    @Test
    void sameSiteIdCanBeUsedInDifferentWorlds() throws Exception {
        UUID firstWorld = UUID.randomUUID();
        UUID secondWorld = UUID.randomUUID();
        SettlementPlacementLedger ledger = new SettlementPlacementLedger(temporaryDirectory);

        ledger.begin(firstWorld, "village_001", PLAN_HASH);
        ledger.begin(secondWorld, "village_001", PLAN_HASH);

        assertNotNull(ledger.find(firstWorld, "village_001"));
        assertNotNull(ledger.find(secondWorld, "village_001"));
    }

    @Test
    void malformedExistingRecordFailsClosedAndIsNotOverwritten() throws Exception {
        UUID worldId = UUID.randomUUID();
        SettlementPlacementLedger ledger = new SettlementPlacementLedger(temporaryDirectory);
        Path record = temporaryDirectory.resolve(worldId + "-village_001.ledger");
        Files.writeString(record, "not a valid ledger\n");

        assertThrows(IOException.class,
                () -> ledger.begin(worldId, "village_001", PLAN_HASH));
        assertEquals("not a valid ledger\n", Files.readString(record));
    }

    @Test
    void refusesToCompleteClaimWithDifferentPlanHash() throws Exception {
        UUID worldId = UUID.randomUUID();
        SettlementPlacementLedger ledger = new SettlementPlacementLedger(temporaryDirectory);
        ledger.begin(worldId, "village_001", PLAN_HASH);

        assertThrows(IOException.class,
                () -> ledger.complete(worldId, "village_001", "b".repeat(64)));
        assertEquals(SettlementPlacementLedger.Status.IN_PROGRESS,
                ledger.find(worldId, "village_001").status());
    }

    @Test
    void rejectsSymlinkedLedgerRecordWithoutReadingOrOverwritingItsTarget() throws Exception {
        UUID worldId = UUID.randomUUID();
        SettlementPlacementLedger ledger = new SettlementPlacementLedger(temporaryDirectory);
        Path target = Files.writeString(temporaryDirectory.resolve("external-ledger.txt"),
                "external record must remain untouched");
        Path record = temporaryDirectory.resolve(worldId + "-village_001.ledger");
        try {
            Files.createSymbolicLink(record, target);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            org.junit.jupiter.api.Assumptions.assumeTrue(false,
                    "Symbolic links are unavailable in this environment.");
            return;
        }

        assertThrows(IOException.class, () -> ledger.find(worldId, "village_001"));
        assertThrows(IOException.class, () -> ledger.begin(worldId, "village_001", PLAN_HASH));
        assertEquals("external record must remain untouched", Files.readString(target));
    }

    @Test
    void refusesLedgerDirectoryThatIsASymbolicLink() throws Exception {
        Path target = Files.createDirectory(temporaryDirectory.resolve("external-ledger-directory"));
        Path link = temporaryDirectory.resolve("ledger-link");
        try {
            Files.createSymbolicLink(link, target);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            org.junit.jupiter.api.Assumptions.assumeTrue(false,
                    "Directory symbolic links are unavailable in this environment.");
            return;
        }

        assertThrows(IOException.class, () -> new SettlementPlacementLedger(link));
    }

    @Test
    void rejectsUnsafeSiteIdsAndInvalidPlanHashes() throws Exception {
        SettlementPlacementLedger ledger = new SettlementPlacementLedger(temporaryDirectory);
        UUID worldId = UUID.randomUUID();

        assertThrows(IllegalArgumentException.class,
                () -> ledger.begin(worldId, "../outside", PLAN_HASH));
        assertThrows(IllegalArgumentException.class,
                () -> ledger.begin(worldId, "village_001", "not-a-sha256"));
    }
}
