package net.therian.worldgen;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class TherianWorldGenPluginTest {
    @TempDir
    Path directory;

    @Test
    void resolvesWorldAsDirectChildOfContainer() throws Exception {
        Path container = directory.resolve("worlds");

        assertEquals(container.resolve("therian").toAbsolutePath().normalize(),
                TherianWorldGenPlugin.resolveWorldFolder(container, "therian"));
    }

    @Test
    void rejectsTraversalAndNestedWorldNames() {
        Path container = directory.resolve("worlds");

        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, "../outside"));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, "nested/therian"));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, "nested/../therian"));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, "."));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, ".."));
    }

    @Test
    void rejectsAbsoluteAndBlankWorldNames() {
        Path container = directory.resolve("worlds");

        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, directory.resolve("external").toString()));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, "  "));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(container, ""));
    }

    @Test
    void rejectsMissingContainerOrWorldName() {
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(null, "therian"));
        assertThrows(IOException.class,
                () -> TherianWorldGenPlugin.resolveWorldFolder(directory, null));
    }
}
