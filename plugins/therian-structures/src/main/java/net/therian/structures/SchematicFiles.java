package net.therian.structures;

import com.sk89q.worldedit.extent.clipboard.io.ClipboardFormat;
import com.sk89q.worldedit.extent.clipboard.io.ClipboardFormats;

import java.io.File;
import java.io.ByteArrayInputStream;
import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.nio.channels.Channels;
import java.nio.channels.SeekableByteChannel;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.zip.GZIPInputStream;
import java.util.ArrayList;
import java.util.List;

final class SchematicFiles {
    static final long MAX_UNCOMPRESSED_BYTES = 8L * 1024L * 1024L;
    private static final long MAX_FILE_BYTES = 32L * 1024L * 1024L;

    private SchematicFiles() {}

    static List<File> list(File directory) throws IOException {
        return list(directory, MAX_FILE_BYTES);
    }

    static List<File> list(File directory, long maximumBytes) throws IOException {
        if (maximumBytes < 1) {
            throw new IllegalArgumentException("maximumBytes must be positive");
        }
        File canonicalDirectory = canonicalDirectory(directory);
        File[] candidates = directory.listFiles((parent, name) -> name.endsWith(".schem"));
        if (candidates == null) {
            throw new IOException("could not list the schematic directory");
        }

        List<File> valid = new ArrayList<>();
        for (File candidate : candidates) {
            try {
                File file = resolve(canonicalDirectory, candidate);
                long size = file.length();
                if (size > 0 && size <= maximumBytes) {
                    valid.add(file);
                }
            } catch (IOException | SecurityException ignored) {
                // Invalid paths are omitted from the user-facing list.
            }
        }
        return List.copyOf(valid);
    }

    static File resolve(File directory, File candidate) throws IOException {
        File canonicalDirectory = canonicalDirectory(directory);
        Path candidatePath = candidate.toPath().toAbsolutePath().normalize();
        if (!canonicalDirectory.toPath().equals(candidatePath.getParent())) {
            throw new IOException("file must be a direct child of the schematic directory");
        }
        rejectSymbolicLinkComponents(candidatePath);
        if (Files.isSymbolicLink(candidatePath)) {
            throw new IOException("symbolic links are not supported");
        }

        BasicFileAttributes attributes = Files.readAttributes(
                candidatePath, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
        if (!attributes.isRegularFile()) {
            throw new IOException("schematic must be a regular file");
        }
        return candidatePath.toFile();
    }

    record ValidatedData(byte[] compressedBytes, long uncompressedBytes) {}

    static ValidatedData readValidated(File file, long maxCompressedBytes, long maxUncompressedBytes)
            throws IOException {
        byte[] compressed;
        try (InputStream input = open(file, maxCompressedBytes)) {
            compressed = input.readAllBytes();
        }
        long uncompressedBytes = validateGzipSize(compressed, maxUncompressedBytes);
        return new ValidatedData(compressed, uncompressedBytes);
    }

    static long validateGzipSize(byte[] compressed, long maxUncompressedBytes) throws IOException {
        if (compressed == null || compressed.length == 0) {
            throw new IOException("schematic data is empty");
        }
        if (maxUncompressedBytes <= 0) {
            throw new IllegalArgumentException("maxUncompressedBytes must be positive");
        }
        try (GZIPInputStream input = new GZIPInputStream(new ByteArrayInputStream(compressed))) {
            byte[] buffer = new byte[8192];
            long total = 0;
            int read;
            while ((read = input.read(buffer)) != -1) {
                if (read > maxUncompressedBytes - total) {
                    throw new IOException("uncompressed schematic data exceeds "
                            + maxUncompressedBytes + " bytes");
                }
                total += read;
            }
            return total;
        }
    }

    static ClipboardFormat findFormat(byte[] data) throws IOException {
        if (data == null || data.length == 0) {
            throw new IOException("schematic data is empty");
        }
        return ClipboardFormats.findByInputStream(() -> new ByteArrayInputStream(data));
    }

    static long validateGzipSize(File file, long maxUncompressedBytes) throws IOException {
        if (maxUncompressedBytes <= 0) {
            throw new IllegalArgumentException("maxUncompressedBytes must be positive");
        }

        try (InputStream compressed = open(file);
             GZIPInputStream input = new GZIPInputStream(compressed)) {
            byte[] buffer = new byte[8192];
            long total = 0;
            int read;
            while ((read = input.read(buffer)) != -1) {
                if (read > maxUncompressedBytes - total) {
                    throw new IOException("uncompressed schematic data exceeds "
                            + maxUncompressedBytes + " bytes");
                }
                total += read;
            }
            return total;
        }
    }

    static ClipboardFormat findFormat(File file) throws IOException {
        try {
            return ClipboardFormats.findByInputStream(() -> {
                try {
                    return open(file);
                } catch (IOException exception) {
                    throw new UncheckedIOException(exception);
                }
            });
        } catch (UncheckedIOException exception) {
            throw exception.getCause();
        }
    }

    static InputStream open(File file) throws IOException {
        return open(file, MAX_FILE_BYTES);
    }

    static InputStream open(File file, long maximumBytes) throws IOException {
        if (maximumBytes < 1) {
            throw new IllegalArgumentException("maximumBytes must be positive");
        }

        Path path = file.toPath().toAbsolutePath().normalize();
        rejectSymbolicLinkComponents(path);
        Path parent = path.getParent();
        if (parent == null || !Files.isDirectory(parent, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("file parent must be a regular non-symlink directory");
        }
        BasicFileAttributes before = Files.readAttributes(
                path, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
        if (!before.isRegularFile() || before.size() <= 0 || before.size() > maximumBytes) {
            throw new IOException("schematic must be a regular file between 1 byte and "
                    + maximumBytes + " bytes");
        }

        SeekableByteChannel channel = Files.newByteChannel(
                path, StandardOpenOption.READ, LinkOption.NOFOLLOW_LINKS);
        try {
            long openedSize = channel.size();
            BasicFileAttributes opened = Files.readAttributes(
                    path, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
            if (!sameFile(before, opened) || openedSize != opened.size()) {
                throw new IOException("schematic changed while opening");
            }
            if (openedSize <= 0 || openedSize > maximumBytes) {
                throw new IOException("opened schematic exceeds the allowed size");
            }
            return new BoundedSchematicInputStream(
                    Channels.newInputStream(channel), channel, path, opened, maximumBytes);
        } catch (IOException | RuntimeException exception) {
            try {
                channel.close();
            } catch (IOException closeException) {
                exception.addSuppressed(closeException);
            }
            throw exception;
        }
    }

    private static File canonicalDirectory(File directory) throws IOException {
        Path path = directory.toPath().toAbsolutePath().normalize();
        rejectSymbolicLinkComponents(path);
        if (!Files.isDirectory(path, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("schematic directory must be a regular non-symlink directory");
        }
        return path.toFile();
    }

    private static void rejectSymbolicLinkComponents(Path path) throws IOException {
        Path absolute = path.toAbsolutePath().normalize();
        Path current = absolute.getRoot();
        if (current == null) {
            throw new IOException("path must be absolute");
        }
        for (Path component : absolute) {
            current = current.resolve(component);
            if (Files.isSymbolicLink(current)) {
                throw new IOException("symbolic links are not supported in schematic paths");
            }
        }
    }

    private static boolean sameFile(BasicFileAttributes first, BasicFileAttributes second) {
        return first.isRegularFile()
                && second.isRegularFile()
                && java.util.Objects.equals(first.fileKey(), second.fileKey())
                && first.size() == second.size()
                && first.lastModifiedTime().equals(second.lastModifiedTime())
                && first.creationTime().equals(second.creationTime());
    }

    private static final class BoundedSchematicInputStream extends FilterInputStream {
        private final SeekableByteChannel channel;
        private final Path path;
        private final BasicFileAttributes opened;
        private final long maximumBytes;
        private long bytesRead;
        private boolean closed;

        private BoundedSchematicInputStream(InputStream input, SeekableByteChannel channel,
                                            Path path, BasicFileAttributes opened, long maximumBytes) {
            super(input);
            this.channel = channel;
            this.path = path;
            this.opened = opened;
            this.maximumBytes = maximumBytes;
        }

        @Override
        public int read() throws IOException {
            if (bytesRead > maximumBytes) {
                throw tooLarge();
            }
            int value = super.read();
            if (value >= 0) {
                count(1);
            }
            return value;
        }

        @Override
        public int read(byte[] buffer, int offset, int length) throws IOException {
            if (length == 0) {
                return 0;
            }
            if (bytesRead > maximumBytes) {
                throw tooLarge();
            }
            int allowed = (int) Math.min((long) length, maximumBytes - bytesRead + 1L);
            int read = super.read(buffer, offset, allowed);
            if (read > 0) {
                count(read);
            }
            return read;
        }

        @Override
        public long skip(long amount) throws IOException {
            if (amount <= 0) {
                return 0;
            }
            if (bytesRead > maximumBytes) {
                throw tooLarge();
            }
            long allowed = Math.min(amount, maximumBytes - bytesRead + 1L);
            long skipped = super.skip(allowed);
            if (skipped > 0) {
                count(skipped);
            }
            return skipped;
        }

        private void count(long amount) throws IOException {
            bytesRead += amount;
            if (bytesRead > maximumBytes) {
                throw tooLarge();
            }
        }

        private IOException tooLarge() {
            return new IOException("schematic grew beyond the allowed " + maximumBytes + " bytes while reading");
        }

        @Override
        public void close() throws IOException {
            if (closed) {
                return;
            }
            closed = true;
            IOException failure = null;
            try {
                BasicFileAttributes current = Files.readAttributes(
                        path, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
                if (channel.size() != opened.size() || !sameFile(opened, current)) {
                    failure = new IOException("schematic changed while it was being read");
                }
            } catch (IOException exception) {
                failure = exception;
            }

            try {
                super.close();
            } catch (IOException exception) {
                if (failure == null) {
                    failure = exception;
                } else {
                    failure.addSuppressed(exception);
                }
            }
            if (failure != null) {
                throw failure;
            }
        }
    }
}
