package net.therian.core.items;

import net.therian.core.profile.CharacterAttribute;
import org.bukkit.Material;
import org.bukkit.configuration.ConfigurationSection;
import org.bukkit.configuration.InvalidConfigurationException;
import org.bukkit.configuration.file.YamlConfiguration;

import java.io.IOException;
import java.nio.file.Path;
import java.util.EnumMap;
import java.util.Locale;
import java.util.Map;

/** Loads the server-owned item catalogue from plugins/THERIAN/items.yml. */
public final class ItemCatalogLoader {
    private ItemCatalogLoader() {
    }

    public static ItemRegistry load(Path file) throws IOException {
        if (file == null) throw new IllegalArgumentException("Item catalogue path cannot be null");
        YamlConfiguration yaml = new YamlConfiguration();
        try {
            yaml.load(file.toFile());
        } catch (InvalidConfigurationException exception) {
            throw new IOException("Invalid THERIAN item catalogue YAML: " + file, exception);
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

            try {
                registry.register(new ItemDefinition(id, name, material, slot, bonuses));
            } catch (IllegalArgumentException exception) {
                throw invalid(file, entryKey, exception.getMessage(), exception);
            }
        }
        return registry;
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
