package net.therian.structures;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.abort;

class SettlementCheckpointFileTest {
    @TempDir
    Path temporaryDirectory;

    @Test
    void writesAndReplacesCheckpointAtomically() throws IOException {
        Path target = temporaryDirectory.resolve("settlement-progress.yml");

        SettlementCheckpointFile.writeAtomically(target, "next_building: 1\n");
        assertEquals("next_building: 1\n", Files.readString(target));

        SettlementCheckpointFile.writeAtomically(target, "next_building: 2\n");
        assertEquals("next_building: 2\n", Files.readString(target));
        try (var files = Files.list(temporaryDirectory)) {
            assertEquals(List.of(target), files.toList());
        }
    }

    @Test
    void doesNotFollowLegacyPredictableTemporarySymlink() throws IOException {
        Path target = temporaryDirectory.resolve("settlement-progress.yml");
        Path protectedFile = temporaryDirectory.resolve("protected.txt");
        Path legacyTemporary = temporaryDirectory.resolve("settlement-progress.yml.tmp");
        Files.writeString(protectedFile, "do not overwrite");
        createSymlinkOrAbort(legacyTemporary, protectedFile);

        SettlementCheckpointFile.writeAtomically(target, "complete: false\n");

        assertEquals("do not overwrite", Files.readString(protectedFile));
        assertTrue(Files.isSymbolicLink(legacyTemporary));
        assertEquals("complete: false\n", Files.readString(target));
    }

    @Test
    void rejectsSymbolicLinkCheckpointTarget() throws IOException {
        Path target = temporaryDirectory.resolve("settlement-progress.yml");
        Path protectedFile = temporaryDirectory.resolve("protected.txt");
        Files.writeString(protectedFile, "preserve");
        createSymlinkOrAbort(target, protectedFile);

        assertThrows(IOException.class,
                () -> SettlementCheckpointFile.writeAtomically(target, "complete: true\n"));

        assertEquals("preserve", Files.readString(protectedFile));
        assertTrue(Files.isSymbolicLink(target));
    }

    private static void createSymlinkOrAbort(Path link, Path target) throws IOException {
        try {
            Files.createSymbolicLink(link, target);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            abort("Symbolic links are unavailable in this test environment: " + exception.getMessage());
        }
        assertFalse(Files.exists(link, java.nio.file.LinkOption.NOFOLLOW_LINKS) && !Files.isSymbolicLink(link));
    }
}
