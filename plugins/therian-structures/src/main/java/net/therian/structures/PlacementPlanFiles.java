package net.therian.structures;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.ReadableByteChannel;
import java.nio.channels.SeekableByteChannel;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.Objects;

/** Reads one bounded, regular plan file without following a final-component symlink. */
final class PlacementPlanFiles {
    private PlacementPlanFiles() { }

    static byte[] read(Path path, long maximumBytes) throws IOException {
        Objects.requireNonNull(path, "path");
        validateLimit(maximumBytes);
        rejectSymbolicLinksInPath(path);

        BasicFileAttributes before = attributes(path);
        requireAllowedFile(before, maximumBytes);

        try (SeekableByteChannel channel = Files.newByteChannel(
                path, StandardOpenOption.READ, LinkOption.NOFOLLOW_LINKS)) {
            rejectSymbolicLinksInPath(path);
            BasicFileAttributes opened = attributes(path);
            if (!sameFile(before, opened) || channel.size() != opened.size()) {
                throw new IOException("Файл плана изменился во время открытия.");
            }

            byte[] bytes = readBounded(channel, maximumBytes);
            rejectSymbolicLinksInPath(path);
            BasicFileAttributes after = attributes(path);
            if (!sameFile(opened, after)
                    || channel.size() != opened.size()
                    || bytes.length != opened.size()) {
                throw new IOException("Файл плана изменился во время чтения.");
            }
            return bytes;
        }
    }

    static byte[] readBounded(ReadableByteChannel channel, long maximumBytes) throws IOException {
        Objects.requireNonNull(channel, "channel");
        validateLimit(maximumBytes);

        int initialCapacity = (int) Math.min(maximumBytes, 8192L);
        ByteArrayOutputStream output = new ByteArrayOutputStream(initialCapacity);
        ByteBuffer buffer = ByteBuffer.allocate(8192);
        while (true) {
            buffer.clear();
            int remainingWithOverflowProbe = (int) Math.min(
                    buffer.capacity(), maximumBytes - output.size() + 1L);
            buffer.limit(remainingWithOverflowProbe);

            int count = channel.read(buffer);
            if (count < 0) {
                break;
            }
            if (count == 0) {
                throw new IOException("Канал чтения не передал данные и не сообщил об окончании файла.");
            }
            if ((long) output.size() + count > maximumBytes) {
                throw new IOException("Размер плана превышает лимит " + maximumBytes + " байт.");
            }
            output.write(buffer.array(), 0, count);
        }
        return output.toByteArray();
    }

    static String decodeUtf8(byte[] bytes) throws CharacterCodingException {
        Objects.requireNonNull(bytes, "bytes");
        return StandardCharsets.UTF_8.newDecoder()
                .onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT)
                .decode(ByteBuffer.wrap(bytes))
                .toString();
    }

    /**
     * Resolves a regular file directly inside a trusted directory while preserving
     * the original child path for the later NOFOLLOW_LINKS open.
     */
    static Path resolveRegularChild(Path directory, String fileName) throws IOException {
        Objects.requireNonNull(directory, "directory");
        Objects.requireNonNull(fileName, "fileName");
        rejectSymbolicLinksInPath(directory);
        Path name = Path.of(fileName);
        if (fileName.isBlank() || name.isAbsolute() || name.getNameCount() != 1
                || !name.getFileName().toString().equals(fileName)) {
            throw new IOException("Имя файла должно быть одним компонентом пути.");
        }

        Path canonicalDirectory = directory.toFile().getCanonicalFile().toPath();
        Path candidate = canonicalDirectory.resolve(name);
        BasicFileAttributes candidateAttributes = attributes(candidate);
        if (!candidateAttributes.isRegularFile() || candidateAttributes.isSymbolicLink()) {
            throw new IOException("Файл должен быть обычным файлом, не символической ссылкой.");
        }

        Path canonicalCandidate = candidate.toFile().getCanonicalFile().toPath();
        if (!canonicalDirectory.equals(canonicalCandidate.getParent())) {
            throw new IOException("Файл выходит за пределы разрешённого каталога.");
        }
        return candidate;
    }

    static void rejectSymbolicLinksInPath(Path path) throws IOException {
        Objects.requireNonNull(path, "path");
        Path absolute = path.toAbsolutePath().normalize();
        Path cursor = absolute.getRoot();
        if (cursor == null) {
            throw new IOException("Путь должен иметь корень файловой системы: " + absolute);
        }
        for (Path segment : absolute) {
            cursor = cursor.resolve(segment);
            if (Files.isSymbolicLink(cursor)) {
                throw new IOException("Символические ссылки в путях размещения запрещены: " + cursor);
            }
        }
    }

    private static BasicFileAttributes attributes(Path path) throws IOException {
        return Files.readAttributes(path, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
    }

    private static void requireAllowedFile(BasicFileAttributes attributes, long maximumBytes)
            throws IOException {
        if (!attributes.isRegularFile() || attributes.isSymbolicLink()
                || attributes.size() <= 0 || attributes.size() > maximumBytes) {
            throw new IOException("План должен быть обычным файлом размером от 1 до "
                    + maximumBytes + " байт.");
        }
    }

    private static boolean sameFile(BasicFileAttributes expected, BasicFileAttributes actual) {
        if (!actual.isRegularFile()
                || expected.size() != actual.size()
                || !expected.lastModifiedTime().equals(actual.lastModifiedTime())) {
            return false;
        }

        Object expectedKey = expected.fileKey();
        Object actualKey = actual.fileKey();
        if (expectedKey != null || actualKey != null) {
            return Objects.equals(expectedKey, actualKey);
        }
        // Some providers do not expose file keys. Creation time is the best
        // portable identity fallback available through BasicFileAttributes.
        return expected.creationTime().equals(actual.creationTime());
    }

    private static void validateLimit(long maximumBytes) {
        if (maximumBytes < 1 || maximumBytes > Integer.MAX_VALUE) {
            throw new IllegalArgumentException("maximumBytes must be between 1 and Integer.MAX_VALUE");
        }
    }
}
