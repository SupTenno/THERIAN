package net.therian.core.profile;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Properties;
import java.util.UUID;

/**
 * File storage implementation. Call from a worker thread, never the server thread.
 */
public final class ProfileStorage implements ProfileRepository {
    private static final int SCHEMA_VERSION = 1;
    private final Path directory;

    public ProfileStorage(Path directory) {
        this.directory = directory;
    }

    @Override
    public PlayerProfile load(UUID playerId, String playerName) throws IOException {
        Path file = profilePath(playerId);
        Path backup = backupPath(playerId);

        if (Files.exists(file)) {
            try {
                return readProfile(file, playerId, playerName);
            } catch (UnsupportedProfileSchemaException exception) {
                throw exception;
            } catch (IOException primaryFailure) {
                if (!Files.exists(backup)) {
                    throw primaryFailure;
                }
                try {
                    PlayerProfile recovered = readProfile(backup, playerId, playerName);
                    restoreBackup(backup, file);
                    return recovered;
                } catch (IOException backupFailure) {
                    primaryFailure.addSuppressed(backupFailure);
                    throw new IOException("Primary and backup profile are unreadable for " + playerId,
                            primaryFailure);
                }
            }
        }

        if (Files.exists(backup)) {
            PlayerProfile recovered = readProfile(backup, playerId, playerName);
            restoreBackup(backup, file);
            return recovered;
        }
        return PlayerProfile.create(playerId, playerName);
    }

    private PlayerProfile readProfile(Path file, UUID playerId, String playerName) throws IOException {
        Properties data = new Properties();
        try (InputStream input = Files.newInputStream(file)) {
            data.load(input);
        }

        int schema;
        try {
            schema = Integer.parseInt(required(data, "schema"));
        } catch (NumberFormatException exception) {
            throw new IOException("Invalid profile schema for " + playerId, exception);
        }
        if (schema != SCHEMA_VERSION) {
            throw new UnsupportedProfileSchemaException(
                    "Unsupported profile schema " + schema + " for " + playerId);
        }

        try {
            UUID storedId = UUID.fromString(required(data, "uuid"));
            if (!storedId.equals(playerId)) {
                throw new IOException("Profile UUID does not match its file name: " + playerId);
            }
            return new PlayerProfile(
                    storedId,
                    required(data, "name"),
                    Integer.parseInt(required(data, "level")),
                    Long.parseLong(required(data, "experience")),
                    Integer.parseInt(required(data, "strength")),
                    Integer.parseInt(required(data, "vitality")),
                    Integer.parseInt(required(data, "agility")),
                    Integer.parseInt(required(data, "intelligence"))
            ).withName(playerName);
        } catch (IllegalArgumentException exception) {
            throw new IOException("Invalid profile data for " + playerId, exception);
        }
    }

    @Override
    public void save(PlayerProfile profile) throws IOException {
        Files.createDirectories(directory);
        Path target = profilePath(profile.playerId());
        Path temporary = directory.resolve(profile.playerId() + ".properties.tmp");
        Path backup = backupPath(profile.playerId());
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

        try {
            try (OutputStream output = Files.newOutputStream(temporary)) {
                data.store(output, "THERIAN player profile");
            }

            if (Files.exists(target)) {
                boolean primaryIsValid;
                try {
                    readProfile(target, profile.playerId(), profile.playerName());
                    primaryIsValid = true;
                } catch (UnsupportedProfileSchemaException exception) {
                    throw new IOException("Refusing to overwrite a profile with an unsupported schema: "
                            + profile.playerId(), exception);
                } catch (IOException primaryFailure) {
                    primaryIsValid = false;
                    if (!Files.exists(backup)) {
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
                    // Use a unique temp file so stale paths cannot redirect the backup copy.
                    backupTemporary = Files.createTempFile(directory,
                            profile.playerId() + ".", ".properties.bak.tmp");
                    // If the current valid file cannot be backed up, do not replace it.
                    Files.copy(target, backupTemporary, StandardCopyOption.REPLACE_EXISTING);
                    moveReplace(backupTemporary, backup);
                }
            } else if (Files.exists(backup)) {
                // Keep a valid backup intact when the primary file is missing.
                readProfile(backup, profile.playerId(), profile.playerName());
            }
            moveReplace(temporary, target);
        } finally {
            Files.deleteIfExists(temporary);
            if (backupTemporary != null) {
                Files.deleteIfExists(backupTemporary);
            }
        }
    }

    private void restoreBackup(Path backup, Path target) throws IOException {
        Path temporary = Files.createTempFile(directory, target.getFileName().toString(), ".restore.tmp");
        try {
            Files.copy(backup, temporary, StandardCopyOption.REPLACE_EXISTING);
            moveReplace(temporary, target);
        } finally {
            Files.deleteIfExists(temporary);
        }
    }

    private static void moveReplace(Path source, Path target) throws IOException {
        try {
            Files.move(source, target, StandardCopyOption.ATOMIC_MOVE,
                    StandardCopyOption.REPLACE_EXISTING);
        } catch (AtomicMoveNotSupportedException exception) {
            Files.move(source, target, StandardCopyOption.REPLACE_EXISTING);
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
        if (value == null || value.isBlank()) {
            throw new IOException("Missing profile property: " + key);
        }
        return value;
    }

    private static final class UnsupportedProfileSchemaException extends IOException {
        private UnsupportedProfileSchemaException(String message) {
            super(message);
        }
    }
}
