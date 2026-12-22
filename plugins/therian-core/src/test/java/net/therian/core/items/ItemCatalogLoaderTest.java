package net.therian.core.items;

import net.therian.core.profile.CharacterAttribute;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.*;

class ItemCatalogLoaderTest {
    @TempDir
    Path temporaryDirectory;

    @Test
    void loadsDefinitionsAndAttributeBonuses() throws IOException {
        Path file = write("""
                items:
                  iron_sword:
                    id: therian:weapons/iron_sword
                    name: "Железный меч"
                    material: IRON_SWORD
                    slot: MAIN_HAND
                    bonuses:
                      strength: 3
                      agility: 1
                """);

        ItemRegistry registry = ItemCatalogLoader.load(file);
        ItemDefinition sword = registry.get("therian:weapons/iron_sword");

        assertNotNull(sword);
        assertEquals("Железный меч", sword.displayName());
        assertEquals(org.bukkit.Material.IRON_SWORD, sword.material());
        assertEquals(EquipmentSlot.MAIN_HAND, sword.equipmentSlot());
        assertEquals(3, sword.attributeBonuses().get(CharacterAttribute.STRENGTH));
        assertEquals(1, sword.attributeBonuses().get(CharacterAttribute.AGILITY));
    }

    @Test
    void acceptsAnEmptyCatalogue() throws IOException {
        ItemRegistry registry = ItemCatalogLoader.load(write("items: {}\n"));
        assertTrue(registry.all().isEmpty());
    }

    @Test
    void rejectsDuplicateStableIds() throws IOException {
        Path file = write("""
                items:
                  first:
                    id: therian:weapons/shared
                    name: First
                    material: IRON_SWORD
                    slot: MAIN_HAND
                  second:
                    id: therian:weapons/shared
                    name: Second
                    material: DIAMOND_SWORD
                    slot: MAIN_HAND
                """);

        assertThrows(IOException.class, () -> ItemCatalogLoader.load(file));
    }

    @Test
    void rejectsUnknownSlotsAndFractionalBonuses() throws IOException {
        Path badSlot = write("""
                items:
                  item:
                    id: therian:weapons/test
                    name: Test
                    material: IRON_SWORD
                    slot: BACK
                """);
        assertThrows(IOException.class, () -> ItemCatalogLoader.load(badSlot));

        Path fractional = write("""
                items:
                  item:
                    id: therian:weapons/test
                    name: Test
                    material: IRON_SWORD
                    slot: MAIN_HAND
                    bonuses:
                      strength: 1.5
                """);
        assertThrows(IOException.class, () -> ItemCatalogLoader.load(fractional));
    }

    @Test
    void rejectsSymbolicLinksAndPathsOutsideAllowedRoot() throws IOException {
        Path target = write("items: {}\\n");
        Path link = temporaryDirectory.resolve("linked-items.yml");
        try {
            Files.createSymbolicLink(link, target.getFileName());
            assertThrows(IOException.class, () -> ItemCatalogLoader.load(link));
        } catch (UnsupportedOperationException | SecurityException ignored) {
            // Symlink creation is not available in every test environment.
        }

        Path allowedRoot = Files.createDirectory(temporaryDirectory.resolve("allowed"));
        assertThrows(IOException.class, () -> ItemCatalogLoader.load(target, allowedRoot));
    }

    private Path write(String content) throws IOException {
        Path file = temporaryDirectory.resolve("items-" + System.nanoTime() + ".yml");
        Files.writeString(file, content);
        return file;
    }
}
