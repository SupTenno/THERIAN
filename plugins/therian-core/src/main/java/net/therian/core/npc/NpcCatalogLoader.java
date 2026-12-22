package net.therian.core.npc;

import org.bukkit.configuration.ConfigurationSection;
import org.bukkit.configuration.InvalidConfigurationException;
import org.bukkit.configuration.file.YamlConfiguration;

import java.io.IOException;
import java.io.InputStreamReader;
import java.io.Reader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

/** Loads NPC definitions from plugins/THERIAN/npcs.yml. */
public final class NpcCatalogLoader {
    private NpcCatalogLoader() {
    }

    public static NpcRegistry load(Path file, Path allowedRoot) throws IOException {
        if (file == null || allowedRoot == null) {
            throw new IllegalArgumentException("NPC catalogue path and allowed root are required");
        }
        Path root = allowedRoot.toAbsolutePath().normalize();
        Path normalizedFile = file.toAbsolutePath().normalize();
        if (!normalizedFile.startsWith(root)) {
            throw new IOException("NPC catalogue must stay inside the THERIAN data directory");
        }

        if (Files.isSymbolicLink(root)
                || !Files.isDirectory(root, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("NPC catalogue root must be a real directory, not a symbolic link: " + root);
        }
        Path realRoot = root.toRealPath();
        Path cursor = root;
        for (Path segment : root.relativize(normalizedFile)) {
            cursor = cursor.resolve(segment);
            if (Files.isSymbolicLink(cursor)) {
                throw new IOException("Symbolic links are not allowed in the NPC catalogue path: " + cursor);
            }
        }
        if (!Files.isRegularFile(normalizedFile, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("NPC catalogue must be a regular file: " + normalizedFile);
        }
        if (!normalizedFile.toRealPath().startsWith(realRoot)) {
            throw new IOException("NPC catalogue resolves outside the THERIAN data directory");
        }

        YamlConfiguration yaml = new YamlConfiguration();
        try (Reader reader = new InputStreamReader(
                Files.newInputStream(normalizedFile, LinkOption.NOFOLLOW_LINKS), StandardCharsets.UTF_8)) {
            yaml.load(reader);
        } catch (InvalidConfigurationException exception) {
            throw new IOException("Invalid THERIAN NPC catalogue YAML: " + normalizedFile, exception);
        }

        ConfigurationSection section = yaml.getConfigurationSection("npcs");
        if (section == null) {
            throw new IOException("Missing 'npcs' section in THERIAN NPC catalogue: " + normalizedFile);
        }

        List<NpcDefinition> definitions = new ArrayList<>();
        for (String entryKey : section.getKeys(false)) {
            ConfigurationSection npc = section.getConfigurationSection(entryKey);
            if (npc == null) throw invalid(normalizedFile, entryKey, "entry must be a YAML section");

            String id = required(npc, "id", normalizedFile, entryKey);
            String name = required(npc, "name", normalizedFile, entryKey);
            Object rawDialogue = npc.get("dialogue");
            if (!(rawDialogue instanceof List<?> lines) || lines.isEmpty() || lines.size() > 8) {
                throw invalid(normalizedFile, entryKey, "'dialogue' must contain 1..8 text lines");
            }

            List<String> dialogue = new ArrayList<>();
            for (Object line : lines) {
                if (!(line instanceof String text) || text.isBlank() || text.length() > 256) {
                    throw invalid(normalizedFile, entryKey, "dialogue lines must contain 1..256 characters");
                }
                dialogue.add(text);
            }

            try {
                definitions.add(new NpcDefinition(id, name, dialogue));
            } catch (IllegalArgumentException exception) {
                throw invalid(normalizedFile, entryKey, exception.getMessage(), exception);
            }
        }

        try {
            return new NpcRegistry(definitions);
        } catch (IllegalArgumentException exception) {
            throw new IOException("Invalid THERIAN NPC catalogue: " + exception.getMessage(), exception);
        }
    }

    private static String required(ConfigurationSection section, String key, Path file, String entryKey)
            throws IOException {
        String value = section.getString(key);
        if (value == null || value.isBlank()) {
            throw invalid(file, entryKey, "missing or blank '" + key + "'");
        }
        return value.trim();
    }

    private static IOException invalid(Path file, String entryKey, String message) {
        return new IOException("Invalid NPC '" + entryKey + "' in " + file + ": " + message);
    }

    private static IOException invalid(Path file, String entryKey, String message, Throwable cause) {
        return new IOException("Invalid NPC '" + entryKey + "' in " + file + ": " + message, cause);
    }
}
