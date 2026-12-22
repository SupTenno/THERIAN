package net.therian.worldgen;

import java.io.EOFException;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.ReadableByteChannel;
import java.nio.channels.WritableByteChannel;

/** Channel helpers that fail closed instead of spinning when an operation makes no progress. */
final class TerrainBundleChannelIo {
    private TerrainBundleChannelIo() {}

    static void readFully(ReadableByteChannel channel, ByteBuffer buffer, String description)
            throws IOException {
        while (buffer.hasRemaining()) {
            int read = channel.read(buffer);
            if (read < 0) {
                throw new EOFException(description + " is truncated");
            }
            if (read == 0) {
                throw new IOException(description + " made no read progress");
            }
        }
    }

    /**
     * Reads until EOF or until the destination buffer is full. Returns the number of bytes read.
     */
    static int readUntilEofOrFull(
            ReadableByteChannel channel,
            ByteBuffer buffer,
            String description
    ) throws IOException {
        int startPosition = buffer.position();
        while (buffer.hasRemaining()) {
            int read = channel.read(buffer);
            if (read < 0) {
                break;
            }
            if (read == 0) {
                throw new IOException(description + " made no read progress");
            }
        }
        return buffer.position() - startPosition;
    }

    static void writeFully(WritableByteChannel channel, ByteBuffer buffer, String description)
            throws IOException {
        while (buffer.hasRemaining()) {
            int written = channel.write(buffer);
            if (written < 0) {
                throw new IOException(description + " returned an invalid negative write count");
            }
            if (written == 0) {
                throw new IOException(description + " made no write progress");
            }
        }
    }
}
