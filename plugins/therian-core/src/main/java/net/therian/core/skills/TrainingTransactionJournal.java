package net.therian.core.skills;

import net.therian.core.storage.StoragePathLocks;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.channels.Channels;
import java.nio.channels.FileChannel;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Optional;
import java.util.Properties;
import java.util.UUID;

/**
 * Versioned, per-transaction file journal.
 *
 * All methods perform blocking disk I/O and must be called off the Paper
 * server thread. A single journal instance should be owned by one serialized
 * storage executor; synchronization protects calls within that instance.
 */
public final class TrainingTransactionJournal {
    private static final System.Logger LOGGER =
            System.getLogger(TrainingTransactionJournal.class.getName());
    private static final String FILE_SUFFIX = ".training.properties";
    private static final long MAX_JOURNAL_FILE_BYTES = 12L * 1024 * 1024;
    private final Path directory;

    public TrainingTransactionJournal(Path directory) {
        if (directory == null) throw new IllegalArgumentException("directory cannot be null");
        this.directory = directory.toAbsolutePath().normalize();
    }

    /**
     * Persists the initial intent before the caller mutates the inventory.
     */
    public synchronized void create(TrainingTransactionRecord record) throws IOException {
        try (var pathLock = StoragePathLocks.acquire(directory)) {
            if (record == null) throw new IllegalArgumentException("record cannot be null");
            if (record.state() != TrainingTransactionState.PREPARED) {
                throw new IllegalArgumentException("A new transaction must start in PREPARED");
            }
            Path target = path(record.playerId(), record.transactionId());
            if (Files.exists(target, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("Training transaction already exists: " + record.transactionId());
            }
            writeAtomically(record, target, false);
        
            
        }
    }

    /**
     * Persists exactly one legal state transition. Immutable transaction data
     * and inventory snapshots cannot be replaced by an update.
     */
    public synchronized void update(TrainingTransactionRecord updated) throws IOException {
        try (var pathLock = StoragePathLocks.acquire(directory)) {
            if (updated == null) throw new IllegalArgumentException("updated record cannot be null");
            if (!validateRootDirectory()) {
                throw new IOException("Training journal directory does not exist: " + directory);
            }
            Path playerDirectory = playerDirectory(updated.playerId());
            if (!Files.isDirectory(playerDirectory, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("Player training journal directory is missing or unsafe: " + playerDirectory);
            }
            Path target = path(updated.playerId(), updated.transactionId());
            if (!Files.isRegularFile(target, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("Training transaction does not exist: " + updated.transactionId());
            }

            TrainingTransactionRecord current = readFile(target);
            if (!sameReservation(current, updated)) {
                throw new IOException("Immutable training transaction data cannot be changed: "
                        + updated.transactionId());
            }
            if (current.equals(updated)) return;
            try {
                current.state().transitionTo(updated.state());
            } catch (IllegalStateException exception) {
                throw new IOException("Invalid training transaction update for " + updated.transactionId(), exception);
            }
            writeAtomically(updated, target, true);
        
            
        }
    }

    public synchronized Optional<TrainingTransactionRecord> load(UUID playerId, UUID transactionId)
            throws IOException {
        try (var pathLock = StoragePathLocks.acquire(directory)) {
            if (playerId == null || transactionId == null) {
                throw new IllegalArgumentException("playerId and transactionId are required");
            }
            if (!validateRootDirectory()) return Optional.empty();
            Path playerDirectory = playerDirectory(playerId);
            if (Files.notExists(playerDirectory, LinkOption.NOFOLLOW_LINKS)) return Optional.empty();
            if (!Files.isDirectory(playerDirectory, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("Player training journal path is not a directory: " + playerDirectory);
            }
            Path target = path(playerId, transactionId);
            if (Files.notExists(target, LinkOption.NOFOLLOW_LINKS)) return Optional.empty();
            if (!Files.isRegularFile(target, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("Training transaction path is not a regular file: " + transactionId);
            }
            TrainingTransactionRecord record = readFile(target);
            if (!record.transactionId().equals(transactionId) || !record.playerId().equals(playerId)) {
                throw new IOException("Training transaction identity does not match its player directory or file name: "
                        + transactionId);
            }
            return Optional.of(record);
        
            
        }
    }

    /**
     * Returns all unresolved records for a player in creation order.
     * RECOVERY_REQUIRED records are intentionally included.
     */
    public synchronized List<TrainingTransactionRecord> findUnresolved(UUID playerId) throws IOException {
        try (var pathLock = StoragePathLocks.acquire(directory)) {
            if (playerId == null) throw new IllegalArgumentException("playerId cannot be null");
            if (!validateRootDirectory()) return List.of();
            Path playerDirectory = playerDirectory(playerId);
            if (Files.notExists(playerDirectory, LinkOption.NOFOLLOW_LINKS)) return List.of();
            if (!Files.isDirectory(playerDirectory, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("Player training journal path is not a directory: " + playerDirectory);
            }

            List<TrainingTransactionRecord> result = new ArrayList<>();
            try (DirectoryStream<Path> files = Files.newDirectoryStream(playerDirectory, "*" + FILE_SUFFIX)) {
                for (Path file : files) {
                    if (!Files.isRegularFile(file, LinkOption.NOFOLLOW_LINKS)) {
                        throw new IOException("Training transaction path is not a regular file: " + file);
                    }
                    TrainingTransactionRecord record = readFile(file);
                    if (!file.getFileName().toString().equals(record.transactionId() + FILE_SUFFIX)
                            || !record.playerId().equals(playerId)) {
                        throw new IOException("Training transaction identity does not match its player directory or file name: "
                                + file);
                    }
                    if (record.isUnresolved()) result.add(record);
                }
            }
            result.sort(Comparator.comparingLong(TrainingTransactionRecord::createdAtEpochMillis)
                    .thenComparing(record -> record.transactionId().toString()));
            return List.copyOf(result);
        
            
        }
    }

    private void writeAtomically(TrainingTransactionRecord record, Path target, boolean replace)
            throws IOException {
        ensureDirectory(target.getParent());
        if (Files.isSymbolicLink(target)) {
            throw new IOException("Refusing to write a symbolic-link training transaction: " + target);
        }
        Path temporary = Files.createTempFile(target.getParent(),
                record.transactionId() + ".", ".training.tmp");
        try {
            Properties data = toProperties(record);
            try (FileChannel channel = FileChannel.open(
                    temporary, StandardOpenOption.WRITE, StandardOpenOption.TRUNCATE_EXISTING,
                    LinkOption.NOFOLLOW_LINKS)) {
                OutputStream output = Channels.newOutputStream(channel);
                data.store(output, "THERIAN training transaction");
                output.flush();
                channel.force(true);
            }
            if (Files.isSymbolicLink(temporary)
                    || !Files.isRegularFile(temporary, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("Temporary training transaction changed to an unsafe file: " + temporary);
            }
            if (Files.isSymbolicLink(target)) {
                throw new IOException("Refusing to replace a symbolic-link training transaction: " + target);
            }

            if (replace) {
                Files.move(temporary, target,
                        StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            } else {
                if (Files.exists(target, LinkOption.NOFOLLOW_LINKS)) {
                    throw new IOException("Training transaction already exists: " + record.transactionId());
                }
                Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE);
            }
            // The file itself is forced above. Persist the rename metadata too,
            // including the player-directory entry created for a first record.
            forceDirectory(target.getParent());
            forceDirectory(directory);
        } finally {
            try {
                Files.deleteIfExists(temporary);
            } catch (IOException | SecurityException ignored) {
                // The committed journal record must not be reported as failed
                // solely because best-effort temporary-file cleanup failed.
            }
        }
    }

    /**
     * Best-effort directory metadata sync after an atomic rename. Some supported
     * filesystems/providers cannot open directory channels; file contents have
     * already been forced, so that limitation must not turn a committed journal
     * write into an ambiguous failure.
     */
    private static void forceDirectory(Path directory) {
        try (FileChannel channel = FileChannel.open(directory, StandardOpenOption.READ)) {
            channel.force(true);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            LOGGER.log(System.Logger.Level.WARNING,
                    "Could not force training journal directory metadata " + directory, exception);
        }
    }

    private boolean validateRootDirectory() throws IOException {
        if (Files.notExists(directory, LinkOption.NOFOLLOW_LINKS)) return false;
        if (Files.isSymbolicLink(directory) || !Files.isDirectory(directory, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Training journal directory must be a non-symlink directory: " + directory);
        }
        return true;
    }

    private void ensureDirectory(Path targetDirectory) throws IOException {
        boolean rootExisted = Files.exists(directory, LinkOption.NOFOLLOW_LINKS);
        Files.createDirectories(directory);
        if (Files.isSymbolicLink(directory) || !Files.isDirectory(directory, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Training journal directory must be a non-symlink directory: " + directory);
        }
        if (!rootExisted && directory.getParent() != null) {
            // The journal root is created lazily. Sync its parent so the root
            // directory entry itself survives a crash, not just files inside it.
            forceDirectory(directory.getParent());
        }
        if (!targetDirectory.equals(directory)) {
            Files.createDirectories(targetDirectory);
            if (Files.isSymbolicLink(targetDirectory)
                    || !Files.isDirectory(targetDirectory, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("Player training journal directory must not be a symlink: "
                        + targetDirectory);
            }
        }
    }

    private static Properties toProperties(TrainingTransactionRecord record) {
        Properties data = new Properties();
        data.setProperty("schema", Integer.toString(record.schemaVersion()));
        data.setProperty("transaction_id", record.transactionId().toString());
        data.setProperty("player_id", record.playerId().toString());
        data.setProperty("skill_id", record.skillId());
        data.setProperty("source", record.source().name());
        data.setProperty("resource_kind", record.resourceKind().name());
        data.setProperty("resource_amount", Integer.toString(record.resourceAmount()));
        data.setProperty("created_at_epoch_ms", Long.toString(record.createdAtEpochMillis()));
        data.setProperty("state", record.state().name());
        data.setProperty("before_snapshot", record.beforeSnapshot());
        data.setProperty("after_snapshot", record.afterSnapshot());
        data.setProperty("last_reason", record.lastReason());
        return data;
    }

    private static TrainingTransactionRecord readFile(Path file) throws IOException {
        if (!Files.isRegularFile(file, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Training transaction path is not a regular file: " + file);
        }
        long fileSize = Files.size(file);
        if (fileSize <= 0 || fileSize > MAX_JOURNAL_FILE_BYTES) {
            throw new IOException("Training transaction file has an invalid size: " + file);
        }
        Properties data = new Properties();
        try (InputStream input = Files.newInputStream(file, LinkOption.NOFOLLOW_LINKS)) {
            data.load(input);
        }

        try {
            int schema = Integer.parseInt(required(data, "schema"));
            if (schema != TrainingTransactionRecord.CURRENT_SCHEMA_VERSION) {
                throw new IOException("Unsupported training transaction schema " + schema + " in " + file);
            }
            return new TrainingTransactionRecord(
                    UUID.fromString(required(data, "transaction_id")),
                    UUID.fromString(required(data, "player_id")),
                    required(data, "skill_id"),
                    TrainingTransactionRecord.Source.valueOf(required(data, "source")),
                    TrainingTransactionRecord.ResourceKind.valueOf(required(data, "resource_kind")),
                    Integer.parseInt(required(data, "resource_amount")),
                    Long.parseLong(required(data, "created_at_epoch_ms")),
                    schema,
                    TrainingTransactionState.valueOf(required(data, "state")),
                    required(data, "before_snapshot"),
                    required(data, "after_snapshot"),
                    required(data, "last_reason")
            );
        } catch (IllegalArgumentException exception) {
            throw new IOException("Invalid training transaction data in " + file, exception);
        }
    }

    private static String required(Properties data, String key) throws IOException {
        String value = data.getProperty(key);
        if (value == null || value.isBlank()) {
            throw new IOException("Missing training transaction property: " + key);
        }
        return value;
    }

    private static boolean sameReservation(TrainingTransactionRecord left, TrainingTransactionRecord right) {
        return left.transactionId().equals(right.transactionId())
                && left.playerId().equals(right.playerId())
                && left.skillId().equals(right.skillId())
                && left.source() == right.source()
                && left.resourceKind() == right.resourceKind()
                && left.resourceAmount() == right.resourceAmount()
                && left.createdAtEpochMillis() == right.createdAtEpochMillis()
                && left.schemaVersion() == right.schemaVersion()
                && left.beforeSnapshot().equals(right.beforeSnapshot())
                && left.afterSnapshot().equals(right.afterSnapshot());
    }

    private Path playerDirectory(UUID playerId) {
        return directory.resolve(playerId.toString());
    }

    private Path path(UUID playerId, UUID transactionId) {
        return playerDirectory(playerId).resolve(transactionId + FILE_SUFFIX);
    }
}
