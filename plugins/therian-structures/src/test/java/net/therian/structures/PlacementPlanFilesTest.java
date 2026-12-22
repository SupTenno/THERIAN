package net.therian.structures;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.Channels;
import java.nio.channels.ReadableByteChannel;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

class PlacementPlanFilesTest {
    @TempDir
    Path temporaryDirectory;

    @Test
    void readsExactBytesFromARegularPlanFile() throws IOException {
        byte[] expected = "{\"site_id\":\"village_001\"}".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        Path plan = Files.write(temporaryDirectory.resolve("village.json"), expected);

        assertArrayEquals(expected, PlacementPlanFiles.read(plan, 1024));
    }

    @Test
    void rejectsEmptyAndOversizedPlanFiles() throws IOException {
        Path empty = Files.createFile(temporaryDirectory.resolve("empty.json"));
        Path oversized = Files.writeString(temporaryDirectory.resolve("oversized.json"), "12345");

        assertThrows(IOException.class, () -> PlacementPlanFiles.read(empty, 4));
        assertThrows(IOException.class, () -> PlacementPlanFiles.read(oversized, 4));
    }

    @Test
    void refusesToFollowAPlanSymbolicLink() throws IOException {
        Path target = Files.writeString(temporaryDirectory.resolve("outside.json"), "{}");
        Path link = temporaryDirectory.resolve("linked.json");
        try {
            Files.createSymbolicLink(link, target);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            assumeTrue(false, "Symbolic links are unavailable in this environment.");
            return;
        }

        assertThrows(IOException.class, () -> PlacementPlanFiles.read(link, 1024));
    }

    @Test
    void boundedReaderRejectsTheFirstByteBeyondTheLimit() {
        byte[] data = "12345".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        assertThrows(IOException.class,
                () -> PlacementPlanFiles.readBounded(
                        Channels.newChannel(new ByteArrayInputStream(data)), 4));
    }

    @Test
    void boundedReaderRejectsAChannelThatMakesNoProgress() {
        ReadableByteChannel stalled = new ReadableByteChannel() {
            private boolean open = true;

            @Override
            public int read(ByteBuffer destination) {
                return 0;
            }

            @Override
            public boolean isOpen() {
                return open;
            }

            @Override
            public void close() {
                open = false;
            }
        };

        assertThrows(IOException.class, () -> PlacementPlanFiles.readBounded(stalled, 4));
    }

    @Test
    void boundedReaderAcceptsTheExactLimit() throws IOException {
        byte[] data = "1234".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        assertArrayEquals(data, PlacementPlanFiles.readBounded(
                Channels.newChannel(new ByteArrayInputStream(data)), 4));
    }
}
