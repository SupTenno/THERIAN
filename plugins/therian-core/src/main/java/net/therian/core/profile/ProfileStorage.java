package net.therian.core.profile;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.*;
import java.util.stream.Collectors;

/** Versioned profile storage. All methods must run off the Paper server thread. */
public final class ProfileStorage {
    private static final int SCHEMA_VERSION = 2;
    private final Path directory;

    public ProfileStorage(Path directory) { this.directory = directory; }

    public PlayerProfile load(UUID playerId, String playerName) throws IOException {
        Path file = profilePath(playerId);
        if (!Files.exists(file)) return PlayerProfile.create(playerId, playerName);
        Properties data = new Properties();
        try (InputStream input = Files.newInputStream(file)) { data.load(input); }

        try {
            int schema = Integer.parseInt(required(data, "schema"));
            if (schema < 1 || schema > SCHEMA_VERSION)
                throw new IOException("Unsupported profile schema " + schema + " for " + playerId);
            UUID storedId = UUID.fromString(required(data, "uuid"));
            if (!storedId.equals(playerId)) throw new IOException("Profile UUID mismatch: " + playerId);

            Set<String> skills = schema >= 2 ? parseSet(data.getProperty("skills", "")) : Set.of();
            Map<String, Integer> mastery = schema >= 2 ? parseMastery(data.getProperty("weapon_mastery", "")) : Map.of();
            // Schema 1 is migrated in memory with empty skill/mastery collections.
            return new PlayerProfile(storedId, playerName,
                    Integer.parseInt(required(data, "level")),
                    Long.parseLong(required(data, "experience")),
                    Integer.parseInt(required(data, "strength")),
                    Integer.parseInt(required(data, "vitality")),
                    Integer.parseInt(required(data, "agility")),
                    Integer.parseInt(required(data, "intelligence")), skills, mastery);
        } catch (IllegalArgumentException exception) {
            throw new IOException("Invalid profile data for " + playerId, exception);
        }
    }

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
        data.setProperty("skills", profile.learnedSkills().stream().sorted().collect(Collectors.joining(",")));
        data.setProperty("weapon_mastery", profile.weaponMastery().entrySet().stream()
                .sorted(Map.Entry.comparingByKey())
                .map(e -> e.getKey() + "=" + e.getValue()).collect(Collectors.joining(",")));
        try {
            try (OutputStream output = Files.newOutputStream(temporary)) {
                data.store(output, "THERIAN player profile");
            }
            try {
                Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            } catch (AtomicMoveNotSupportedException exception) {
                Files.move(temporary, target, StandardCopyOption.REPLACE_EXISTING);
            }
        } finally {
            Files.deleteIfExists(temporary);
        }
    }

    private static Set<String> parseSet(String raw) {
        if (raw.isBlank()) return Set.of();
        Set<String> result = new HashSet<>();
        for (String id : raw.split(",")) {
            if (!id.matches("[a-z0-9_.-]+:[a-z0-9_./-]+")) throw new IllegalArgumentException("Invalid skill ID");
            if (!result.add(id)) throw new IllegalArgumentException("Duplicate skill ID");
        }
        return Set.copyOf(result);
    }

    private static Map<String, Integer> parseMastery(String raw) {
        if (raw.isBlank()) return Map.of();
        Map<String, Integer> result = new HashMap<>();
        for (String pair : raw.split(",")) {
            int separator = pair.lastIndexOf('=');
            if (separator < 1) throw new IllegalArgumentException("Invalid mastery entry");
            String id = pair.substring(0, separator);
            int value = Integer.parseInt(pair.substring(separator + 1));
            if (!id.matches("[a-z0-9_.-]+:[a-z0-9_./-]+") || value < 0 || value > 100
                    || result.putIfAbsent(id, value) != null)
                throw new IllegalArgumentException("Invalid mastery entry");
        }
        return Map.copyOf(result);
    }

    private Path profilePath(UUID id) { return directory.resolve(id + ".properties"); }
    private static String required(Properties data, String key) throws IOException {
        String value = data.getProperty(key);
        if (value == null || value.isBlank()) throw new IOException("Missing profile property: " + key);
        return value;
    }
}
