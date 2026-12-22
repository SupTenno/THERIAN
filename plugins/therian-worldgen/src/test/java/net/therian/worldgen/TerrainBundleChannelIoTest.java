package net.therian.worldgen;

import org.junit.jupiter.api.Test;

import java.io.ByteArrayOutputStream;
import java.io.EOFException;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.ReadableByteChannel;
import java.nio.channels.WritableByteChannel;
import java.util.Arrays;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class TerrainBundleChannelIoTest {
    @Test
    void rejectsReadableChannelThatMakesNoProgress() {
        ByteBuffer buffer = ByteBuffer.allocate(1);
        assertThrows(IOException.class, () -> TerrainBundleChannelIo.readFully(
                new StubReadableChannel(new byte[] {1}, 1, true), buffer, "test input"));
    }

    @Test
    void rejectsBoundedReadChannelThatMakesNoProgress() {
        ByteBuffer buffer = ByteBuffer.allocate(4);
        assertThrows(IOException.class, () -> TerrainBundleChannelIo.readUntilEofOrFull(
                new StubReadableChannel(new byte[] {1}, 1, true), buffer, "test sidecar"));
    }

    @Test
    void rejectsTruncatedInput() {
        ByteBuffer buffer = ByteBuffer.allocate(2);
        assertThrows(EOFException.class, () -> TerrainBundleChannelIo.readFully(
                new StubReadableChannel(new byte[] {1}, 1, false), buffer, "test input"));
    }

    @Test
    void rejectsWritableChannelThatMakesNoProgress() {
        ByteBuffer buffer = ByteBuffer.wrap(new byte[] {1});
        assertThrows(IOException.class, () -> TerrainBundleChannelIo.writeFully(
                new StubWritableChannel(1, true), buffer, "test output"));
    }

    @Test
    void completesShortReadsAndWritesWithoutLosingBytes() throws Exception {
        byte[] expected = new byte[] {1, 2, 3, 4, 5};
        ByteBuffer input = ByteBuffer.allocate(expected.length);
        int bytesRead = TerrainBundleChannelIo.readUntilEofOrFull(
                new StubReadableChannel(expected, 2, false), input, "test input");

        assertEquals(expected.length, bytesRead);
        assertArrayEquals(expected, input.array());

        ByteBuffer output = ByteBuffer.wrap(expected.clone());
        StubWritableChannel writable = new StubWritableChannel(2, false);
        TerrainBundleChannelIo.writeFully(writable, output, "test output");
        assertArrayEquals(expected, writable.bytes());
        assertEquals(0, output.remaining());
    }

    @Test
    void boundedReadReturnsOnlyBytesAddedToNonEmptyBuffer() throws Exception {
        ByteBuffer input = ByteBuffer.allocate(5);
        input.put((byte) 9);
        int bytesRead = TerrainBundleChannelIo.readUntilEofOrFull(
                new StubReadableChannel(new byte[] {1, 2}, 2, false), input, "test input");

        assertEquals(2, bytesRead);
        assertArrayEquals(new byte[] {9, 1, 2, 0, 0}, input.array());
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

        @Override public boolean isOpen() { return true; }
        @Override public void close() {}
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

        private byte[] bytes() { return output.toByteArray(); }
        @Override public boolean isOpen() { return true; }
        @Override public void close() {}
    }
}
