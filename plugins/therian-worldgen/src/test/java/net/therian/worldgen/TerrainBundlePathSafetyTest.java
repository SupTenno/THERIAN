package net.therian.worldgen;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.abort;

class TerrainBundlePathSafetyTest {
    @TempDir
    Path directory;

    @Test
    void acceptsRegularPathAndRejectsSymlinkInParent() throws Exception {
        Path realDirectory = Files.createDirectory(directory.resolve("real"));
        Path file = Files.createFile(realDirectory.resolve("terrain.bundle"));
        TerrainBundlePathSafety.rejectSymbolicLinks(file);

        Path link = directory.resolve("linked");
        createSymlinkOrAbort(link, realDirectory);
        assertThrows(IOException.class,
                () -> TerrainBundlePathSafety.rejectSymbolicLinks(link.resolve("terrain.bundle")));
    }

    @Test
    void doesNotNormalizeAwaySymlinkBeforeParentTraversal() throws Exception {
        Path realDirectory = Files.createDirectory(directory.resolve("real-target"));
        Path link = directory.resolve("linked-target");
        createSymlinkOrAbort(link, realDirectory);

        Path pathContainingParentTraversal = link.resolve("..").resolve("outside.bundle");
        assertThrows(IOException.class,
                () -> TerrainBundlePathSafety.rejectSymbolicLinks(pathContainingParentTraversal));
    }

    private static void createSymlinkOrAbort(Path link, Path target) throws IOException {
        try {
            Files.createSymbolicLink(link, target);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            abort("Symbolic links are unavailable in this test environment: " + exception.getMessage());
        }
        assertTrue(Files.isSymbolicLink(link));
    }
}
