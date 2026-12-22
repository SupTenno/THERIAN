package net.therian.structures;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.ReadableByteChannel;
import java.nio.channels.WritableByteChannel;
import java.util.Arrays;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.BasicFileAttributes;
import java.nio.file.attribute.FileTime;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class SettlementPlacementLedgerTest {
    @Test
    void boundedLedgerReaderRejectsAChannelThatMakesNoProgress() {
        ReadableByteChannel stalled = new StubReadableChannel(new byte[] {1}, 1, true);
        assertThrows(IOException.class, () -> SettlementPlacementLedger.readBounded(stalled, 4));
    }

    @Test
    void boundedLedgerReaderAcceptsExactLimitAndRejectsFirstExtraByte() throws Exception {
        byte[] exact = "1234".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        assertArrayEquals(exact, SettlementPlacementLedger.readBounded(
                new StubReadableChannel(exact, 2, false), 4));

        byte[] oversized = "12345".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        assertThrows(IOException.class, () -> SettlementPlacementLedger.readBounded(
                new StubReadableChannel(oversized, 2, false), 4));
    }

    @Test
    void ledgerWriterRejectsAChannelThatMakesNoProgress() {
        WritableByteChannel stalled = new StubWritableChannel(1, true);
        assertThrows(IOException.class, () -> SettlementPlacementLedger.writeFully(
                stalled, ByteBuffer.wrap(new byte[] {1})));
    }

    @Test
    void ledgerWriterCompletesShortWritesWithoutLosingBytes() throws Exception {
        byte[] expected = new byte[] {1, 2, 3, 4, 5};
        StubWritableChannel channel = new StubWritableChannel(2, false);
        SettlementPlacementLedger.writeFully(channel, ByteBuffer.wrap(expected.clone()));
        assertArrayEquals(expected, channel.bytes());
    }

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
    void rejectsLedgerRecordContainingMalformedUtf8() throws Exception {
        UUID worldId = UUID.randomUUID();
        SettlementPlacementLedger ledger = new SettlementPlacementLedger(temporaryDirectory);
        Path record = temporaryDirectory.resolve(worldId + "-village_001.ledger");
        Files.write(record, new byte[] {(byte) 0xC3, (byte) 0x28});

        assertThrows(IOException.class, () -> ledger.find(worldId, "village_001"));
    }

    @Test
    void rejectsLedgerDirectoryInsideSymbolicLinkParent() throws Exception {
        Path realParent = Files.createDirectory(temporaryDirectory.resolve("real-parent"));
        Path linkedParent = temporaryDirectory.resolve("linked-parent");
        try {
            Files.createSymbolicLink(linkedParent, realParent);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            org.junit.jupiter.api.Assumptions.assumeTrue(false,
                    "Directory symbolic links are unavailable in this environment.");
            return;
        }

        assertThrows(IOException.class,
                () -> new SettlementPlacementLedger(linkedParent.resolve("ledger")));
        assertFalse(Files.exists(realParent.resolve("ledger")));
    }

    @Test
    void checksDirectoryCreationTimeWhenFileKeysAreUnavailable() {
        FileTime firstTime = FileTime.fromMillis(1_000L);
        BasicFileAttributes expected = new StubDirectoryAttributes(null, firstTime);
        BasicFileAttributes same = new StubDirectoryAttributes(null, firstTime);
        BasicFileAttributes replaced = new StubDirectoryAttributes(null, FileTime.fromMillis(2_000L));
        BasicFileAttributes differentKey = new StubDirectoryAttributes("directory-b", firstTime);
        BasicFileAttributes expectedKey = new StubDirectoryAttributes("directory-a", firstTime);

        assertTrue(SettlementPlacementLedger.sameDirectoryIdentity(expected, same));
        assertFalse(SettlementPlacementLedger.sameDirectoryIdentity(expected, replaced));
        assertFalse(SettlementPlacementLedger.sameDirectoryIdentity(expectedKey, differentKey));
    }

    private static final class StubDirectoryAttributes implements BasicFileAttributes {
        private final Object key;
        private final FileTime creationTime;

        private StubDirectoryAttributes(Object key, FileTime creationTime) {
            this.key = key;
            this.creationTime = creationTime;
        }

        @Override public FileTime lastModifiedTime() { return creationTime; }
        @Override public FileTime lastAccessTime() { return creationTime; }
        @Override public FileTime creationTime() { return creationTime; }
        @Override public boolean isRegularFile() { return false; }
        @Override public boolean isDirectory() { return true; }
        @Override public boolean isSymbolicLink() { return false; }
        @Override public boolean isOther() { return false; }
        @Override public long size() { return 0L; }
        @Override public Object fileKey() { return key; }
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
    
    private static final class StubReadableChannel implements ReadableByteChannel {
        private final byte[] bytes;
        private final int maxChunk;
        private final boolean noProgress;
        private int offset;

        private StubReadableChannel(byte[] bytes, int maxChunk, boolean noProgress) {
            this.bytes = Arrays.copyOf(bytes, bytes.length);
            this.maxChunk = maxChunk;
            this.noProgress = noProgress;
        }

        @Override
        public int read(ByteBuffer destination) {
            if (noProgress) {
                return 0;
            }
            if (offset == bytes.length) {
                return -1;
            }
            int count = Math.min(Math.min(maxChunk, destination.remaining()), bytes.length - offset);
            destination.put(bytes, offset, count);
            offset += count;
            return count;
        }

        @Override
        public boolean isOpen() {
            return true;
        }

        @Override
        public void close() {}
    }

    private static final class StubWritableChannel implements WritableByteChannel {
        private final int maxChunk;
        private final boolean noProgress;
        private final ByteArrayOutputStream output = new ByteArrayOutputStream();

        private StubWritableChannel(int maxChunk, boolean noProgress) {
            this.maxChunk = maxChunk;
            this.noProgress = noProgress;
        }

        @Override
        public int write(ByteBuffer source) {
            if (noProgress) {
                return 0;
            }
            int count = Math.min(maxChunk, source.remaining());
            for (int index = 0; index < count; index++) {
                output.write(source.get());
            }
            return count;
        }

        private byte[] bytes() {
            return output.toByteArray();
        }

        @Override
        public boolean isOpen() {
            return true;
        }

        @Override
        public void close() {}
    }

}
