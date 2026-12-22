package net.therian.core.storage;

import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertThrows;

class PathSafetyTest {
    @TempDir
    Path directory;

    @Test
    void acceptsRegularAbsolutePath() throws IOException {
        Path root = Files.createDirectory(directory.resolve("root"));
        Path file = Files.writeString(root.resolve("items.yml"), "items: {}\n");

        assertDoesNotThrow(() -> PathSafety.rejectSymbolicLinks(file));
    }

    @Test
    void rejectsSymbolicLinkInAncestorOfTarget() throws IOException {
        Path realRoot = Files.createDirectory(directory.resolve("real-root"));
        Files.writeString(realRoot.resolve("items.yml"), "items: {}\n");
        Path linkedRoot = directory.resolve("linked-root");
        createSymbolicLinkOrSkip(linkedRoot, realRoot);

        assertThrows(IOException.class,
                () -> PathSafety.rejectSymbolicLinks(linkedRoot.resolve("items.yml")));
    }

    @Test
    void rejectsSymbolicLinkAtFinalPath() throws IOException {
        Path target = Files.writeString(directory.resolve("target.yml"), "items: {}\n");
        Path link = directory.resolve("linked.yml");
        createSymbolicLinkOrSkip(link, target);

        assertThrows(IOException.class, () -> PathSafety.rejectSymbolicLinks(link));
    }

    private static void createSymbolicLinkOrSkip(Path link, Path target) throws IOException {
        try {
            Files.createSymbolicLink(link, target);
        } catch (UnsupportedOperationException | SecurityException exception) {
            Assumptions.abort("Symbolic links are not supported by this test environment: "
                    + exception.getMessage());
        } catch (IOException exception) {
            Assumptions.abort("Could not create a symbolic link in this test environment: "
                    + exception.getMessage());
        }
    }
}
