package net.therian.core;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.*;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

class PluginDataPathsTest {
    @TempDir
    Path temporaryDirectory;

    @Test
    void resolvesNestedRelativeDirectoryInsidePluginFolder() throws IOException {
        Path dataDirectory = Files.createDirectory(temporaryDirectory.resolve("THERIAN"));

        Path resolved = PluginDataPaths.resolveDirectory(dataDirectory, "players/profiles");

        assertEquals(dataDirectory.resolve("players/profiles"), resolved);
    }

    @Test
    void rejectsPathTraversalOutsidePluginFolder() throws IOException {
        Path dataDirectory = Files.createDirectory(temporaryDirectory.resolve("THERIAN"));

        assertThrows(IllegalArgumentException.class,
                () -> PluginDataPaths.resolveDirectory(dataDirectory, "../outside"));
    }

    @Test
    void rejectsAbsolutePath() throws IOException {
        Path dataDirectory = Files.createDirectory(temporaryDirectory.resolve("THERIAN"));

        assertThrows(IllegalArgumentException.class,
                () -> PluginDataPaths.resolveDirectory(dataDirectory, temporaryDirectory.toString()));
    }

    @Test
    void rejectsSymbolicLinkInAnIntermediateDirectory() throws IOException {
        Path dataDirectory = Files.createDirectory(temporaryDirectory.resolve("THERIAN"));
        Path outside = Files.createDirectory(temporaryDirectory.resolve("outside"));
        Path link = dataDirectory.resolve("players");
        try {
            Files.createSymbolicLink(link, outside);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            assumeTrue(false, "Symbolic links are unavailable in this test environment: "
                    + exception.getMessage());
            return;
        }

        assertThrows(IOException.class,
                () -> PluginDataPaths.resolveDirectory(dataDirectory, "players/profiles"));
    }

    @Test
    void rejectsRegularFileAsAnIntermediateDirectory() throws IOException {
        Path dataDirectory = Files.createDirectory(temporaryDirectory.resolve("THERIAN"));
        Files.writeString(dataDirectory.resolve("players"), "not a directory");

        assertThrows(IOException.class,
                () -> PluginDataPaths.resolveDirectory(dataDirectory, "players/profiles"));
    }

    @Test
    void rejectsMissingPluginDataRoot() {
        Path missing = temporaryDirectory.resolve("missing");

        assertThrows(IOException.class,
                () -> PluginDataPaths.resolveDirectory(missing, "players"));
    }
}
