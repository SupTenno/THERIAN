package net.therian.core.npc;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.*;

class NpcCatalogLoaderTest {
    @TempDir
    Path temporaryDirectory;

    @Test
    void loadsUtf8NpcDialogue() throws IOException {
        Path file = write("""
                npcs:
                  village_elder:
                    id: therian:npc/village_elder
                    name: "Староста"
                    dialogue:
                      - "Добро пожаловать в наше поселение."
                      - "Путь на север сейчас опасен."
                """);

        NpcRegistry registry = NpcCatalogLoader.load(file, temporaryDirectory);
        NpcDefinition elder = registry.get("therian:npc/village_elder");

        assertNotNull(elder);
        assertEquals("Староста", elder.displayName());
        assertEquals(2, elder.dialogue().size());
        assertEquals("Добро пожаловать в наше поселение.", elder.dialogue().getFirst());
    }

    @Test
    void acceptsAnEmptyNpcCatalogue() throws IOException {
        NpcRegistry registry = NpcCatalogLoader.load(write("npcs: {}\n"), temporaryDirectory);
        assertTrue(registry.all().isEmpty());
    }

    @Test
    void rejectsInvalidDialogueAndDuplicateIds() throws IOException {
        Path tooManyLines = write("""
                npcs:
                  elder:
                    id: therian:npc/elder
                    name: Elder
                    dialogue:
                      - one
                      - two
                      - three
                      - four
                      - five
                      - six
                      - seven
                      - eight
                      - nine
                """);
        assertThrows(IOException.class,
                () -> NpcCatalogLoader.load(tooManyLines, temporaryDirectory));

        Path duplicate = write("""
                npcs:
                  elder_one:
                    id: therian:npc/elder
                    name: Elder One
                    dialogue: [First]
                  elder_two:
                    id: therian:npc/elder
                    name: Elder Two
                    dialogue: [Second]
                """);
        assertThrows(IOException.class, () -> NpcCatalogLoader.load(duplicate, temporaryDirectory));
    }

    @Test
    void rejectsSymbolicLinksAndPathsOutsideRoot() throws IOException {
        Path target = write("npcs: {}\n");
        Path link = temporaryDirectory.resolve("linked-npcs.yml");
        try {
            Files.createSymbolicLink(link, target.getFileName());
            assertThrows(IOException.class,
                    () -> NpcCatalogLoader.load(link, temporaryDirectory));
        } catch (UnsupportedOperationException | SecurityException | IOException ignored) {
            // Symlink creation may be disabled by the host operating system.
        }

        Path otherRoot = Files.createDirectory(temporaryDirectory.resolve("other-root"));
        assertThrows(IOException.class, () -> NpcCatalogLoader.load(target, otherRoot));
    }


    @Test
    void rejectsSymbolicLinkAsCatalogueRoot() throws IOException {
        Path file = write("npcs: {}\n");
        Path linkedRoot = temporaryDirectory.resolve("linked-root");
        try {
            Files.createSymbolicLink(linkedRoot, temporaryDirectory);
            assertThrows(IOException.class,
                    () -> NpcCatalogLoader.load(linkedRoot.resolve(file.getFileName()), linkedRoot));
        } catch (UnsupportedOperationException | SecurityException | IOException ignored) {
            // Symlink creation may be disabled by the host operating system.
        }
    }

    @Test
    void rejectsNonTextDialogueEntries() throws IOException {
        Path file = write("""
                npcs:
                  elder:
                    id: therian:npc/elder
                    name: Elder
                    dialogue: [123]
                """);
        assertThrows(IOException.class, () -> NpcCatalogLoader.load(file, temporaryDirectory));
    }

    private Path write(String content) throws IOException {
        Path file = temporaryDirectory.resolve("npcs-" + System.nanoTime() + ".yml");
        Files.writeString(file, content, java.nio.charset.StandardCharsets.UTF_8);
        return file;
    }
}
