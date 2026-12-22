package net.therian.structures;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

class SchematicFilesTest {

    @TempDir
    Path tempDirectory;

    @Test
    void resolvesOnlyRegularFilesDirectlyInsideTheSchematicDirectory() throws IOException {
        Path directory = Files.createDirectory(tempDirectory.resolve("schematics"));
        Path inside = Files.writeString(directory.resolve("house.schem"), "schematic");
        Path outside = Files.writeString(tempDirectory.resolve("outside.schem"), "schematic");

        File resolved = SchematicFiles.resolve(directory.toFile(), inside.toFile());

        assertEquals(inside.toRealPath(), resolved.toPath());
        assertThrows(IOException.class,
                () -> SchematicFiles.resolve(directory.toFile(), outside.toFile()));
    }

    @Test
    void rejectsSymbolicLinksAndDoesNotOpenThem() throws IOException {
        Path directory = Files.createDirectory(tempDirectory.resolve("schematics"));
        Path target = Files.writeString(tempDirectory.resolve("outside.schem"), "schematic");
        Path link = directory.resolve("linked.schem");
        try {
            Files.createSymbolicLink(link, target);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            assumeTrue(false, "Symbolic links are unavailable in this environment.");
            return;
        }

        assertThrows(IOException.class,
                () -> SchematicFiles.resolve(directory.toFile(), link.toFile()));
        assertThrows(IOException.class,
                () -> SchematicFiles.findFormat(link.toFile()));
        assertThrows(IOException.class,
                () -> SchematicFiles.open(link.toFile()));
    }
}
