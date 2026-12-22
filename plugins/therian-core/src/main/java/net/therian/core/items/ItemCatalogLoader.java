package net.therian.core.items;

import net.therian.core.profile.CharacterAttribute;
import net.therian.core.skills.WeaponFamily;
import org.bukkit.Material;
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
import java.util.EnumMap;
import java.util.Locale;
import java.util.Map;

/** Loads the server-owned item catalogue from plugins/THERIAN/items.yml. */
public final class ItemCatalogLoader {
    private ItemCatalogLoader() {
    }

    public static ItemRegistry load(Path file) throws IOException {
        if (file == null || file.toAbsolutePath().getParent() == null) {
            throw new IllegalArgumentException("Item catalogue path must have a parent directory");
        }
        return load(file, file.toAbsolutePath().normalize().getParent());
    }

    public static ItemRegistry load(Path file, Path allowedRoot) throws IOException {
        if (file == null || allowedRoot == null) {
            throw new IllegalArgumentException("Item catalogue path and allowed root are required");
        }
        Path normalizedRoot = allowedRoot.toAbsolutePath().normalize();
        Path normalizedFile = file.toAbsolutePath().normalize();
        if (!normalizedFile.startsWith(normalizedRoot)) {
            throw new IOException("Item catalogue must stay inside the THERIAN data directory");
        }
        rejectSymbolicLinks(normalizedFile);
        if (!Files.isDirectory(normalizedRoot, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Item catalogue root must be a directory: " + normalizedRoot);
        }
        Path realRoot = normalizedRoot.toRealPath();
        if (!Files.isRegularFile(normalizedFile, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Item catalogue must be a regular file: " + normalizedFile);
        }
        if (!normalizedFile.toRealPath().startsWith(realRoot)) {
            throw new IOException("Item catalogue resolves outside the THERIAN data directory");
        }

        YamlConfiguration yaml = new YamlConfiguration();
        try (Reader reader = new InputStreamReader(
                Files.newInputStream(normalizedFile, LinkOption.NOFOLLOW_LINKS), StandardCharsets.UTF_8)) {
            yaml.load(reader);
        } catch (InvalidConfigurationException exception) {
            throw new IOException("Invalid THERIAN item catalogue YAML: " + normalizedFile, exception);
        }

        ConfigurationSection items = yaml.getConfigurationSection("items");
        if (items == null) {
            throw new IOException("Missing 'items' section in THERIAN item catalogue: " + file);
        }

        ItemRegistry registry = new ItemRegistry();
        for (String entryKey : items.getKeys(false)) {
            ConfigurationSection item = items.getConfigurationSection(entryKey);
            if (item == null) {
                throw invalid(file, entryKey, "entry must be a YAML section");
            }

            String id = required(item, "id", file, entryKey);
            String name = required(item, "name", file, entryKey);
            String materialName = required(item, "material", file, entryKey);
            String slotName = required(item, "slot", file, entryKey);

            Material material = Material.matchMaterial(materialName);
            if (material == null || material.isAir() || !material.isItem()) {
                throw invalid(file, entryKey, "unknown or non-item material: " + materialName);
            }

            EquipmentSlot slot = parseEnum(EquipmentSlot.class, slotName, file, entryKey, "slot");
            Map<CharacterAttribute, Integer> bonuses = readBonuses(item.getConfigurationSection("bonuses"),
                    file, entryKey);
            String weaponFamilyId = optionalWeaponFamily(item, file, entryKey);
            if (weaponFamilyId != null && slot != EquipmentSlot.MAIN_HAND) {
                throw invalid(file, entryKey, "'weapon-family' is currently supported only for MAIN_HAND items");
            }

            try {
                registry.register(new ItemDefinition(id, name, material, slot, bonuses, weaponFamilyId));
            } catch (IllegalArgumentException exception) {
                throw invalid(file, entryKey, exception.getMessage(), exception);
            }
        }
        return registry;
    }

    private static void rejectSymbolicLinks(Path path) throws IOException {
        Path cursor = path.getRoot();
        if (cursor == null) {
            throw new IOException("Item catalogue path must be absolute: " + path);
        }
        for (Path segment : path) {
            cursor = cursor.resolve(segment);
            if (Files.isSymbolicLink(cursor)) {
                throw new IOException("Symbolic links are not allowed in the item catalogue path: " + cursor);
            }
        }
    }

    private static String optionalWeaponFamily(
            ConfigurationSection item, Path file, String entryKey) throws IOException {
        Object rawValue = item.get("weapon-family");
        if (rawValue == null) return null;
        if (!(rawValue instanceof String value) || value.isBlank()) {
            throw invalid(file, entryKey, "'weapon-family' must be a non-empty family ID");
        }
        String familyId = value.trim();
        if (WeaponFamily.fromId(familyId) == null) {
            throw invalid(file, entryKey, "unknown weapon family: " + familyId);
        }
        return familyId;
    }

    private static Map<CharacterAttribute, Integer> readBonuses(
            ConfigurationSection section, Path file, String entryKey) throws IOException {
        if (section == null) return Map.of();
        Map<CharacterAttribute, Integer> bonuses = new EnumMap<>(CharacterAttribute.class);
        for (String rawAttribute : section.getKeys(false)) {
            CharacterAttribute attribute = parseEnum(
                    CharacterAttribute.class, rawAttribute, file, entryKey, "bonus attribute");
            Object rawValue = section.get(rawAttribute);
            if (!(rawValue instanceof Number number)) {
                throw invalid(file, entryKey, "bonus '" + rawAttribute + "' must be an integer");
            }
            long value = number.longValue();
            if (number.doubleValue() != (double) value
                    || value < Integer.MIN_VALUE || value > Integer.MAX_VALUE) {
                throw invalid(file, entryKey, "bonus '" + rawAttribute + "' is outside the integer range");
            }
            bonuses.put(attribute, (int) value);
        }
        return Map.copyOf(bonuses);
    }

    private static String required(ConfigurationSection section, String key, Path file, String entryKey)
            throws IOException {
        String value = section.getString(key);
        if (value == null || value.isBlank()) {
            throw invalid(file, entryKey, "missing or blank '" + key + "'");
        }
        return value.trim();
    }

    private static <T extends Enum<T>> T parseEnum(
            Class<T> type, String value, Path file, String entryKey, String field) throws IOException {
        try {
            return Enum.valueOf(type, value.trim().toUpperCase(Locale.ROOT));
        } catch (IllegalArgumentException exception) {
            throw invalid(file, entryKey, "invalid " + field + ": " + value, exception);
        }
    }

    private static IOException invalid(Path file, String entryKey, String message) {
        return new IOException("Invalid item '" + entryKey + "' in " + file + ": " + message);
    }

    private static IOException invalid(Path file, String entryKey, String message, Throwable cause) {
        return new IOException("Invalid item '" + entryKey + "' in " + file + ": " + message, cause);
    }
}
