package net.therian.structures;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.Channels;
import java.nio.channels.ReadableByteChannel;
import java.nio.charset.CharacterCodingException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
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
    void decodesValidUtf8PlanText() throws CharacterCodingException {
        byte[] bytes = "{\"name\":\"деревня\"}".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        assertEquals("{\"name\":\"деревня\"}", PlacementPlanFiles.decodeUtf8(bytes));
    }

    @Test
    void rejectsMalformedUtf8InsteadOfReplacingInvalidBytes() {
        byte[] malformed = new byte[] {(byte) 0xC3, (byte) 0x28};
        assertThrows(CharacterCodingException.class, () -> PlacementPlanFiles.decodeUtf8(malformed));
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
    void resolvesRegularChildWithoutFollowingAnInDirectorySymbolicLink() throws IOException {
        Path target = Files.writeString(temporaryDirectory.resolve("real.schem"), "schematic");
        Path link = temporaryDirectory.resolve("linked.schem");
        try {
            Files.createSymbolicLink(link, target);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            assumeTrue(false, "Symbolic links are unavailable in this environment.");
            return;
        }

        assertThrows(IOException.class,
                () -> PlacementPlanFiles.resolveRegularChild(temporaryDirectory, "linked.schem"));
        assertEquals("schematic", Files.readString(target));
    }

    @Test
    void refusesToReadPlanInsideSymlinkedParentDirectory() throws IOException {
        Path realParent = Files.createDirectory(temporaryDirectory.resolve("real-plan-parent"));
        Files.writeString(realParent.resolve("village.json"), "{}");
        Path linkedParent = temporaryDirectory.resolve("linked-plan-parent");
        try {
            Files.createSymbolicLink(linkedParent, realParent);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            assumeTrue(false, "Directory symbolic links are unavailable in this environment.");
            return;
        }

        assertThrows(IOException.class,
                () -> PlacementPlanFiles.read(linkedParent.resolve("village.json"), 1024));
    }

    @Test
    void resolverRejectsSymlinkedDirectoryBeforeResolvingChild() throws IOException {
        Path realDirectory = Files.createDirectory(temporaryDirectory.resolve("real-schematics"));
        Files.writeString(realDirectory.resolve("house.schem"), "schematic");
        Path linkedDirectory = temporaryDirectory.resolve("linked-schematics");
        try {
            Files.createSymbolicLink(linkedDirectory, realDirectory);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            assumeTrue(false, "Directory symbolic links are unavailable in this environment.");
            return;
        }

        assertThrows(IOException.class,
                () -> PlacementPlanFiles.resolveRegularChild(linkedDirectory, "house.schem"));
    }

    @Test
    void boundedReaderConsumesOnlyOneOverflowProbeByte() {
        byte[] data = new byte[32_768];
        class CountingChannel implements ReadableByteChannel {
            private int offset;

            @Override
            public int read(ByteBuffer destination) {
                int count = Math.min(destination.remaining(), data.length - offset);
                if (count == 0) {
                    return -1;
                }
                destination.put(data, offset, count);
                offset += count;
                return count;
            }

            @Override
            public boolean isOpen() {
                return true;
            }

            @Override
            public void close() {}
            
            int consumed() {
                return offset;
            }
        }
        CountingChannel channel = new CountingChannel();

        assertThrows(IOException.class, () -> PlacementPlanFiles.readBounded(channel, 4));
        assertEquals(5, channel.consumed());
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
