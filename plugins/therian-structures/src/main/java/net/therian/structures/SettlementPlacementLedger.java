package net.therian.structures;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.channels.ReadableByteChannel;
import java.nio.channels.WritableByteChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.Arrays;
import java.util.List;
import java.util.Objects;
import java.util.UUID;
import java.util.regex.Pattern;

/**
 * Durable, fail-closed guard against repeating a settlement placement in a world.
 * A claim is written before the first world mutation. An interrupted claim is
 * intentionally not resumable automatically because a WorldEdit paste can be partial.
 */
final class SettlementPlacementLedger {
    private static final int MAX_RECORD_BYTES = 512;
    private static final Pattern SAFE_ID = Pattern.compile("[a-z0-9_]{3,80}");
    private static final Pattern SHA256 = Pattern.compile("[0-9a-f]{64}");

    enum Status {
        IN_PROGRESS,
        COMPLETED
    }

    record Entry(UUID worldId, String siteId, String planSha256, Status status) { }

    static final class AlreadyClaimedException extends IOException {
        private static final long serialVersionUID = 1L;

        AlreadyClaimedException(Entry entry) {
            super("site_id " + entry.siteId() + " уже запускался в этом мире (" + entry.status()
                    + "). Повторное размещение запрещено до ручной проверки мира.");
        }
    }

    private final Path directory;
    private final BasicFileAttributes directoryAttributes;

    SettlementPlacementLedger(Path directory) throws IOException {
        this.directory = Objects.requireNonNull(directory, "directory")
                .toAbsolutePath().normalize();
        rejectSymbolicLinksInPath(this.directory);
        Files.createDirectories(this.directory);
        rejectSymbolicLinksInPath(this.directory);
        this.directoryAttributes = readDirectoryAttributes();
    }

    synchronized Entry find(UUID worldId, String siteId) throws IOException {
        validateIdentity(worldId, siteId);
        verifyDirectory();
        Path path = recordPath(worldId, siteId);
        if (!Files.exists(path, LinkOption.NOFOLLOW_LINKS)) {
            return null;
        }
        return readRecord(path, worldId, siteId);
    }

    /** Atomically claims a world/site key using CREATE_NEW before any blocks are pasted. */
    synchronized void begin(UUID worldId, String siteId, String planSha256) throws IOException {
        validateIdentity(worldId, siteId);
        validateHash(planSha256);
        verifyDirectory();
        Path path = recordPath(worldId, siteId);
        byte[] contents = encode(new Entry(worldId, siteId, planSha256, Status.IN_PROGRESS));
        try (FileChannel channel = FileChannel.open(path,
                StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE)) {
            writeFully(channel, contents);
            channel.force(true);
        } catch (FileAlreadyExistsException exception) {
            Entry previous = readRecord(path, worldId, siteId);
            throw new AlreadyClaimedException(previous);
        }
        verifyDirectory();
    }

    /**
     * Completes an existing claim with an atomic replacement. If the filesystem
     * cannot guarantee an atomic move, the claim remains IN_PROGRESS and reruns
     * stay blocked rather than risking duplicate structures.
     */
    synchronized void complete(UUID worldId, String siteId, String planSha256) throws IOException {
        validateIdentity(worldId, siteId);
        validateHash(planSha256);
        verifyDirectory();
        Path path = recordPath(worldId, siteId);
        Entry existing = readRecord(path, worldId, siteId);
        if (existing.status() != Status.IN_PROGRESS
                || !existing.planSha256().equals(planSha256)) {
            throw new IOException("Нельзя завершить журнал размещения: состояние или SHA-256 плана изменились.");
        }

        Path temporary = Files.createTempFile(directory, ".placement-ledger-", ".tmp");
        try {
            try (FileChannel channel = FileChannel.open(temporary,
                    StandardOpenOption.WRITE, StandardOpenOption.TRUNCATE_EXISTING,
                    LinkOption.NOFOLLOW_LINKS)) {
                writeFully(channel, encode(new Entry(worldId, siteId, planSha256, Status.COMPLETED)));
                channel.force(true);
            }
            verifyDirectory();
            try {
                Files.move(temporary, path,
                        StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            } catch (AtomicMoveNotSupportedException exception) {
                throw new IOException("Файловая система не поддерживает атомарное завершение журнала; "
                        + "размещение останется заблокированным для повторного запуска.", exception);
            }
        } finally {
            Files.deleteIfExists(temporary);
        }
        verifyDirectory();
    }

    private Path recordPath(UUID worldId, String siteId) {
        return directory.resolve(worldId + "-" + siteId + ".ledger");
    }

    private Entry readRecord(Path path, UUID expectedWorld, String expectedSite) throws IOException {
        verifyDirectory();
        BasicFileAttributes attributes;
        try {
            attributes = Files.readAttributes(path, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
        } catch (IOException exception) {
            throw new IOException("Не удалось прочитать журнал размещения " + path.getFileName(), exception);
        }
        if (!attributes.isRegularFile() || attributes.isSymbolicLink() || attributes.size() > MAX_RECORD_BYTES) {
            throw new IOException("Журнал размещения повреждён или имеет неподдерживаемый тип: "
                    + path.getFileName());
        }
        byte[] bytes;
        try (FileChannel channel = FileChannel.open(path,
                StandardOpenOption.READ, LinkOption.NOFOLLOW_LINKS)) {
            BasicFileAttributes opened = Files.readAttributes(
                    path, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
            if (!sameFile(attributes, opened) || channel.size() != opened.size()) {
                throw new IOException("Журнал размещения изменился во время открытия.");
            }
            bytes = readBounded(channel, MAX_RECORD_BYTES);
            BasicFileAttributes after = Files.readAttributes(
                    path, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
            if (!sameFile(opened, after) || channel.size() != opened.size()
                    || bytes.length != opened.size()) {
                throw new IOException("Журнал размещения изменился во время чтения.");
            }
        }
        List<String> lines = PlacementPlanFiles.decodeUtf8(bytes).lines().toList();
        if (lines.size() != 5 || !"THERIAN_PLACEMENT_LEDGER=1".equals(lines.get(0))
                || !lines.get(1).startsWith("world_uuid=")
                || !lines.get(2).startsWith("site_id=")
                || !lines.get(3).startsWith("plan_sha256=")
                || !lines.get(4).startsWith("status=")) {
            throw new IOException("Журнал размещения имеет неизвестный или повреждённый формат: "
                    + path.getFileName());
        }
        try {
            UUID world = UUID.fromString(lines.get(1).substring("world_uuid=".length()));
            String site = lines.get(2).substring("site_id=".length());
            String hash = lines.get(3).substring("plan_sha256=".length());
            Status status = Status.valueOf(lines.get(4).substring("status=".length()));
            validateIdentity(world, site);
            validateHash(hash);
            if (!world.equals(expectedWorld) || !site.equals(expectedSite)) {
                throw new IOException("Идентификатор журнала не совпадает с ожидаемым world/site.");
            }
            return new Entry(world, site, hash, status);
        } catch (IllegalArgumentException exception) {
            throw new IOException("Журнал размещения содержит некорректные поля: "
                    + path.getFileName(), exception);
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
        // Providers may not expose file keys. Creation time is the available fallback.
        return expected.creationTime().equals(actual.creationTime());
    }

    private static byte[] encode(Entry entry) {
        String text = "THERIAN_PLACEMENT_LEDGER=1\n"
                + "world_uuid=" + entry.worldId() + "\n"
                + "site_id=" + entry.siteId() + "\n"
                + "plan_sha256=" + entry.planSha256() + "\n"
                + "status=" + entry.status().name() + "\n";
        return text.getBytes(StandardCharsets.UTF_8);
    }

    static byte[] readBounded(ReadableByteChannel channel, int maximumBytes) throws IOException {
        Objects.requireNonNull(channel, "channel");
        if (maximumBytes < 1 || maximumBytes > MAX_RECORD_BYTES) {
            throw new IllegalArgumentException("maximumBytes must be between 1 and " + MAX_RECORD_BYTES);
        }

        ByteBuffer buffer = ByteBuffer.allocate(maximumBytes + 1);
        while (buffer.hasRemaining()) {
            int count = channel.read(buffer);
            if (count < 0) {
                break;
            }
            if (count == 0) {
                throw new IOException("Канал чтения журнала не передал данные и не сообщил об окончании файла.");
            }
        }
        if (buffer.position() > maximumBytes) {
            throw new IOException("Размер журнала размещения превышает допустимый предел.");
        }
        return Arrays.copyOf(buffer.array(), buffer.position());
    }

    static void writeFully(WritableByteChannel channel, ByteBuffer buffer) throws IOException {
        Objects.requireNonNull(channel, "channel");
        Objects.requireNonNull(buffer, "buffer");
        while (buffer.hasRemaining()) {
            int count = channel.write(buffer);
            if (count < 0) {
                throw new IOException("Канал записи журнала вернул недопустимое отрицательное число байт.");
            }
            if (count == 0) {
                throw new IOException("Канал записи журнала не продвинулся.");
            }
        }
    }

    private static void writeFully(FileChannel channel, byte[] bytes) throws IOException {
        writeFully(channel, ByteBuffer.wrap(bytes));
    }

    private static void validateIdentity(UUID worldId, String siteId) {
        Objects.requireNonNull(worldId, "worldId");
        if (siteId == null || !SAFE_ID.matcher(siteId).matches()) {
            throw new IllegalArgumentException("site_id должен содержать 3..80 символов a-z, 0-9 или _");
        }
    }

    private static void validateHash(String planSha256) {
        if (planSha256 == null || !SHA256.matcher(planSha256).matches()) {
            throw new IllegalArgumentException("SHA-256 плана должен содержать 64 строчных hex-символа");
        }
    }

    private static void rejectSymbolicLinksInPath(Path path) throws IOException {
        Path absolute = path.toAbsolutePath().normalize();
        Path cursor = absolute.getRoot();
        if (cursor == null) {
            throw new IOException("Каталог журнала должен иметь абсолютный путь.");
        }
        for (Path segment : absolute) {
            cursor = cursor.resolve(segment);
            if (Files.isSymbolicLink(cursor)) {
                throw new IOException("Символические ссылки в пути журнала размещения запрещены: " + cursor);
            }
        }
    }

    private BasicFileAttributes readDirectoryAttributes() throws IOException {
        BasicFileAttributes attributes = Files.readAttributes(
                directory, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
        if (!attributes.isDirectory() || attributes.isSymbolicLink()) {
            throw new IOException("Каталог журнала размещения должен быть обычным каталогом, не ссылкой.");
        }
        return attributes;
    }

    private void verifyDirectory() throws IOException {
        rejectSymbolicLinksInPath(directory);
        BasicFileAttributes actual = readDirectoryAttributes();
        if (!sameDirectoryIdentity(directoryAttributes, actual)) {
            throw new IOException("Каталог журнала размещения был заменён во время работы.");
        }
    }

    static boolean sameDirectoryIdentity(
            BasicFileAttributes expected,
            BasicFileAttributes actual
    ) {
        if (!expected.isDirectory() || !actual.isDirectory() || actual.isSymbolicLink()) {
            return false;
        }
        Object expectedKey = expected.fileKey();
        Object actualKey = actual.fileKey();
        if (expectedKey != null || actualKey != null) {
            return Objects.equals(expectedKey, actualKey);
        }
        return expected.creationTime().equals(actual.creationTime());
    }
}
