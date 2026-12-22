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
        if (!Files.exists(file)) {
            return PlayerProfile.create(playerId, playerName);
        }

        Properties data = new Properties();
        try (InputStream input = Files.newInputStream(file)) {
            data.load(input);
        }

        int schema = Integer.parseInt(required(data, "schema"));
        if (schema != SCHEMA_VERSION) {
            throw new IOException("Unsupported profile schema " + schema + " for " + playerId);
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
            try {
                Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE,
                        StandardCopyOption.REPLACE_EXISTING);
            } catch (AtomicMoveNotSupportedException exception) {
                Files.move(temporary, target, StandardCopyOption.REPLACE_EXISTING);
            }
        } finally {
            Files.deleteIfExists(temporary);
        }
    }

    private Path profilePath(UUID playerId) {
        return directory.resolve(playerId + ".properties");
    }

    private static String required(Properties data, String key) throws IOException {
        String value = data.getProperty(key);
        if (value == null || value.isBlank()) {
            throw new IOException("Missing profile property: " + key);
        }
        return value;
    }
}
