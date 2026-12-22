package net.therian.core.profile;

import net.therian.core.storage.StoragePathLocks;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.channels.Channels;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Properties;
import java.util.Set;
import java.util.UUID;

/**
 * Versioned file storage with a last-known-good backup.
 * All methods must run off the Paper server thread.
 */
public final class ProfileStorage implements ProfileRepository {
    private static final int SCHEMA_VERSION = 2;
    private static final long MAX_PROFILE_FILE_BYTES = 1024L * 1024L;
    private static final System.Logger LOGGER = System.getLogger(ProfileStorage.class.getName());
    private final Path directory;

    public ProfileStorage(Path directory) {
        if (directory == null) throw new IllegalArgumentException("directory cannot be null");
        this.directory = directory.toAbsolutePath().normalize();
    }

    @Override
    public PlayerProfile load(UUID playerId, String playerName) throws IOException {
        try (var pathLock = StoragePathLocks.acquire(directory)) {
            validateDirectory(false);
            if (Files.notExists(directory, LinkOption.NOFOLLOW_LINKS)) {
                return PlayerProfile.create(playerId, playerName);
            }

            Path primary = profilePath(playerId);
            Path backup = backupPath(playerId);
            validateRegularFileIfPresent(primary);
            validateRegularFileIfPresent(backup);

            if (Files.exists(primary, LinkOption.NOFOLLOW_LINKS)) {
                try {
                    return readProfile(primary, playerId, playerName);
                } catch (UnsupportedProfileSchemaException exception) {
                    throw exception;
                } catch (IOException primaryFailure) {
                    if (!Files.exists(backup, LinkOption.NOFOLLOW_LINKS)) throw primaryFailure;
                    try {
                        PlayerProfile recovered = readProfile(backup, playerId, playerName);
                        restoreBackup(backup, primary);
                        return recovered;
                    } catch (IOException backupFailure) {
                        primaryFailure.addSuppressed(backupFailure);
                        throw new IOException("Primary and backup profiles are unreadable for " + playerId,
                                primaryFailure);
                    }
                }
            }

            if (Files.exists(backup, LinkOption.NOFOLLOW_LINKS)) {
                PlayerProfile recovered = readProfile(backup, playerId, playerName);
                restoreBackup(backup, primary);
                return recovered;
            }
            return PlayerProfile.create(playerId, playerName);
        
            
        }
    }

    private PlayerProfile readProfile(Path file, UUID playerId, String playerName) throws IOException {
        validateRegularFileIfPresent(file);
        long fileSize = Files.size(file);
        if (fileSize <= 0 || fileSize > MAX_PROFILE_FILE_BYTES) {
            throw new IOException("Profile file has an invalid size: " + file);
        }
        Properties data = new Properties();
        try (InputStream input = Files.newInputStream(file, LinkOption.NOFOLLOW_LINKS)) {
            data.load(input);
        }

        int schema;
        try {
            schema = Integer.parseInt(required(data, "schema"));
        } catch (NumberFormatException exception) {
            throw new IOException("Invalid profile schema for " + playerId, exception);
        }
        if (schema < 1 || schema > SCHEMA_VERSION) {
            throw new UnsupportedProfileSchemaException(
                    "Unsupported profile schema " + schema + " for " + playerId);
        }

        try {
            UUID storedId = UUID.fromString(required(data, "uuid"));
            if (!storedId.equals(playerId)) {
                throw new IOException("Profile UUID does not match its file name: " + playerId);
            }

            Set<String> skills = schema >= 2 ? parseSkills(data.getProperty("skills", "")) : Set.of();
            Map<String, Integer> mastery = schema >= 2
                    ? parseMastery(data.getProperty("weapon_mastery", "")) : Map.of();

            // Schema v1 profiles are migrated in memory; the next successful save writes v2.
            return new PlayerProfile(
                    storedId,
                    playerName,
                    Integer.parseInt(required(data, "level")),
                    Long.parseLong(required(data, "experience")),
                    Integer.parseInt(required(data, "strength")),
                    Integer.parseInt(required(data, "vitality")),
                    Integer.parseInt(required(data, "agility")),
                    Integer.parseInt(required(data, "intelligence")),
                    skills,
                    mastery
            );
        } catch (IllegalArgumentException exception) {
            throw new IOException("Invalid profile data for " + playerId, exception);
        }
    }

    @Override
    public void save(PlayerProfile profile) throws IOException {
        try (var pathLock = StoragePathLocks.acquire(directory)) {
            if (profile == null) throw new IllegalArgumentException("profile cannot be null");
            validateDirectory(true);
            Path target = profilePath(profile.playerId());
            Path backup = backupPath(profile.playerId());
            validateRegularFileIfPresent(target);
            validateRegularFileIfPresent(backup);

            Path temporary = Files.createTempFile(directory, profile.playerId() + ".", ".properties.tmp");
            Path backupTemporary = null;

            Properties data = new Properties();
            data.setProperty("schema", Integer.toString(SCHEMA_VERSION));
            data.setProperty("uuid", profile.playerId().toString());
            data.setProperty("name", profile.playerName());
            data.setProperty("level", Integer.toString(profile.level()));
            data.setProperty("experience", Long.toString(profile.experience()));
            data.setProperty("strength", Integer.toString(profile.strength()));
            data.setProperty("vitality", Integer.toString(profile.vitality()));
            data.setProperty("agility", Integer.toString(profile.agility()));
            data.setProperty("intelligence", Integer.toString(profile.intelligence()));
            data.setProperty("skills", profile.learnedSkills().stream().sorted()
                    .collect(java.util.stream.Collectors.joining(",")));
            data.setProperty("weapon_mastery", profile.weaponMastery().entrySet().stream()
                    .sorted(Map.Entry.comparingByKey())
                    .map(entry -> entry.getKey() + "=" + entry.getValue())
                    .collect(java.util.stream.Collectors.joining(",")));

            try {
                try (FileChannel channel = FileChannel.open(
                        temporary, StandardOpenOption.WRITE, StandardOpenOption.TRUNCATE_EXISTING,
                        LinkOption.NOFOLLOW_LINKS)) {
                    OutputStream output = Channels.newOutputStream(channel);
                    data.store(output, "THERIAN player profile");
                    output.flush();
                    channel.force(true);
                }

                if (Files.exists(target, LinkOption.NOFOLLOW_LINKS)) {
                    boolean primaryIsValid;
                    try {
                        readProfile(target, profile.playerId(), profile.playerName());
                        primaryIsValid = true;
                    } catch (UnsupportedProfileSchemaException exception) {
                        throw new IOException("Refusing to overwrite a profile with an unsupported schema: "
                                + profile.playerId(), exception);
                    } catch (IOException primaryFailure) {
                        primaryIsValid = false;
                        if (!Files.exists(backup, LinkOption.NOFOLLOW_LINKS)) {
                            throw new IOException("Refusing to overwrite a damaged profile without a backup: "
                                    + profile.playerId(), primaryFailure);
                        }
                        try {
                            readProfile(backup, profile.playerId(), profile.playerName());
                        } catch (IOException backupFailure) {
                            primaryFailure.addSuppressed(backupFailure);
                            throw new IOException("Refusing to overwrite a damaged profile because its backup "
                                    + "is also unreadable: " + profile.playerId(), primaryFailure);
                        }
                    }

                    if (primaryIsValid) {
                        // Never replace the primary if refreshing its backup fails.
                        backupTemporary = Files.createTempFile(directory,
                                profile.playerId() + ".", ".properties.bak.tmp");
                        Files.copy(target, backupTemporary, StandardCopyOption.REPLACE_EXISTING,
                                LinkOption.NOFOLLOW_LINKS);
                        forceFile(backupTemporary);
                        moveReplace(backupTemporary, backup);
                    }
                } else if (Files.exists(backup, LinkOption.NOFOLLOW_LINKS)) {
                    // Preserve and validate the backup before creating a missing primary.
                    readProfile(backup, profile.playerId(), profile.playerName());
                }

                moveReplace(temporary, target);
            } finally {
                cleanupTemporary(temporary);
                cleanupTemporary(backupTemporary);
            }
        
            
        }
    }

    private void restoreBackup(Path backup, Path target) throws IOException {
        validateRegularFileIfPresent(backup);
        validateRegularFileIfPresent(target);
        Path temporary = Files.createTempFile(directory, target.getFileName().toString(), ".restore.tmp");
        try {
            Files.copy(backup, temporary, StandardCopyOption.REPLACE_EXISTING, LinkOption.NOFOLLOW_LINKS);
            forceFile(temporary);
            moveReplace(temporary, target);
        } finally {
            cleanupTemporary(temporary);
        }
    }

    private void validateDirectory(boolean create) throws IOException {
        boolean directoryExisted = Files.exists(directory, LinkOption.NOFOLLOW_LINKS);
        if (create) Files.createDirectories(directory);
        if (Files.notExists(directory, LinkOption.NOFOLLOW_LINKS)) return;
        if (Files.isSymbolicLink(directory)
                || !Files.isDirectory(directory, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Profile storage directory must be a non-symlink directory: " + directory);
        }
        if (create && !directoryExisted && directory.getParent() != null) {
            // Persist the parent entry for a lazily created profile directory.
            forceDirectory(directory.getParent());
        }
    }

    private static void validateRegularFileIfPresent(Path file) throws IOException {
        if (!Files.exists(file, LinkOption.NOFOLLOW_LINKS)) return;
        if (Files.isSymbolicLink(file) || !Files.isRegularFile(file, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Profile storage path must be a non-symlink regular file: " + file);
        }
    }

    /**
     * A cleanup failure must not turn a completed atomic profile replacement
     * into a reported save failure. Callers use save failures to decide whether
     * to refund training resources, so masking a successful commit is unsafe.
     */
    private static void cleanupTemporary(Path temporary) {
        if (temporary == null) return;
        try {
            Files.deleteIfExists(temporary);
        } catch (IOException | SecurityException exception) {
            LOGGER.log(System.Logger.Level.WARNING,
                    "Could not remove temporary profile file " + temporary, exception);
        }
    }

    private static Set<String> parseSkills(String raw) {
        if (raw.isBlank()) return Set.of();
        Set<String> result = new HashSet<>();
        for (String id : raw.split(",", -1)) {
            if (!isNamespacedId(id) || !result.add(id)) {
                throw new IllegalArgumentException("Invalid or duplicate learned skill ID: " + id);
            }
        }
        return Set.copyOf(result);
    }

    private static Map<String, Integer> parseMastery(String raw) {
        if (raw.isBlank()) return Map.of();
        Map<String, Integer> result = new HashMap<>();
        for (String pair : raw.split(",", -1)) {
            int separator = pair.lastIndexOf('=');
            if (separator < 1) throw new IllegalArgumentException("Invalid weapon mastery entry");
            String id = pair.substring(0, separator);
            int value = Integer.parseInt(pair.substring(separator + 1));
            if (!isNamespacedId(id) || value < 0 || value > 100
                    || result.putIfAbsent(id, value) != null) {
                throw new IllegalArgumentException("Invalid or duplicate weapon mastery entry: " + pair);
            }
        }
        return Map.copyOf(result);
    }

    private static boolean isNamespacedId(String value) {
        return value != null && value.matches("[a-z0-9_.-]+:[a-z0-9_./-]+");
    }

    private static void forceFile(Path file) throws IOException {
        try (FileChannel channel = FileChannel.open(file, StandardOpenOption.WRITE, LinkOption.NOFOLLOW_LINKS)) {
            channel.force(true);
        }
    }

    private static void moveReplace(Path source, Path target) throws IOException {
        // Profile data is authoritative. Never downgrade a failed atomic rename
        // to a non-atomic replacement that could leave a truncated/missing file
        // after a crash. On filesystems without atomic moves, fail closed and
        // keep the previous primary/backup intact.
        Files.move(source, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        forceDirectory(target.getParent());
    }

    /**
     * Directory channels are not supported by every filesystem/provider.
     * File contents are forced before rename; directory sync is best effort.
     */
    private static void forceDirectory(Path directory) {
        try (FileChannel channel = FileChannel.open(directory, StandardOpenOption.READ)) {
            channel.force(true);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            LOGGER.log(System.Logger.Level.WARNING,
                    "Could not force profile storage directory metadata " + directory, exception);
        }
    }

    private Path profilePath(UUID playerId) {
        return directory.resolve(playerId + ".properties");
    }

    private Path backupPath(UUID playerId) {
        return directory.resolve(playerId + ".properties.bak");
    }

    private static String required(Properties data, String key) throws IOException {
        String value = data.getProperty(key);
        if (value == null || value.isBlank()) throw new IOException("Missing profile property: " + key);
        return value;
    }

    private static final class UnsupportedProfileSchemaException extends IOException {
        private UnsupportedProfileSchemaException(String message) {
            super(message);
        }
    }
}
