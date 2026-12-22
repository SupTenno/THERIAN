package net.therian.structures;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.File;
import java.io.InputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.List;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPOutputStream;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

class SchematicFilesTest {

    @TempDir
    Path tempDirectory;

    @Test
    void rejectsEmptyAndOversizedFilesUsingTheOpenedChannelSize() throws IOException {
        Path directory = Files.createDirectory(tempDirectory.resolve("size-check"));
        Path empty = Files.createFile(directory.resolve("empty.schem"));
        Path oversized = Files.writeString(directory.resolve("oversized.schem"), "12345");

        assertThrows(IOException.class, () -> SchematicFiles.open(empty.toFile(), 4));
        assertThrows(IOException.class, () -> SchematicFiles.open(oversized.toFile(), 4));
    }

    @Test
    void stopsReadingIfAnOpenedSchematicGrowsPastItsLimit() throws IOException {
        assumeTrue(!System.getProperty("os.name", "").toLowerCase().contains("win"),
                "Concurrent writes to an open file are platform-dependent on Windows.");
        Path directory = Files.createDirectory(tempDirectory.resolve("growth-check"));
        Path file = Files.writeString(directory.resolve("house.schem"), "1234");
        InputStream input = SchematicFiles.open(file.toFile(), 4);
        Files.writeString(file, "5", StandardOpenOption.APPEND);

        assertThrows(IOException.class, input::readAllBytes);
        assertThrows(IOException.class, input::close);
    }

    @Test
    void countsDecompressedGzipBytesWithinLimit() throws IOException {
        Path schematic = tempDirectory.resolve("small.schem");
        byte[] payload = "bounded schematic payload".getBytes(StandardCharsets.UTF_8);
        try (GZIPOutputStream output = new GZIPOutputStream(Files.newOutputStream(schematic))) {
            output.write(payload);
        }

        assertEquals(payload.length,
                SchematicFiles.validateGzipSize(schematic.toFile(), payload.length));
    }

    @Test
    void readsAndValidatesTheExactCompressedBytesUsedByTheClipboardReader() throws IOException {
        Path schematic = tempDirectory.resolve("single-read.schem");
        byte[] payload = "single descriptor validation".getBytes(StandardCharsets.UTF_8);
        try (GZIPOutputStream output = new GZIPOutputStream(Files.newOutputStream(schematic))) {
            output.write(payload);
        }

        SchematicFiles.ValidatedData validated =
                SchematicFiles.readValidated(schematic.toFile(), 1024, payload.length);

        assertEquals(payload.length, validated.uncompressedBytes());
        assertEquals(Files.size(schematic), validated.compressedBytes().length);
        assertEquals(payload.length,
                SchematicFiles.validateGzipSize(validated.compressedBytes(), payload.length));
    }

    @Test
    void rejectsGzipExpansionAboveLimit() throws IOException {
        Path schematic = tempDirectory.resolve("expanded.schem");
        byte[] payload = new byte[4096];
        try (GZIPOutputStream output = new GZIPOutputStream(Files.newOutputStream(schematic))) {
            output.write(payload);
        }

        assertThrows(IOException.class,
                () -> SchematicFiles.validateGzipSize(schematic.toFile(), 1024));
    }

    @Test
    void listsOnlyNonEmptyRegularSchematicFilesWithinTheSizeLimit() throws IOException {
        Path directory = Files.createDirectory(tempDirectory.resolve("list-check"));
        Path valid = Files.writeString(directory.resolve("valid.schem"), "1234");
        Files.createFile(directory.resolve("empty.schem"));
        Files.writeString(directory.resolve("oversized.schem"), "12345");
        Files.createDirectory(directory.resolve("directory.schem"));
        try {
            Files.createSymbolicLink(directory.resolve("linked.schem"), valid.getFileName());
        } catch (IOException | UnsupportedOperationException | SecurityException ignored) {
            // The remaining assertions still cover empty files, directories and size limits.
        }

        assertEquals(List.of(valid.toRealPath().toFile()), SchematicFiles.list(directory.toFile(), 4));
    }

    @Test
    void rejectsSymbolicLinkDirectoryRoots() throws IOException {
        Path actual = Files.createDirectory(tempDirectory.resolve("actual-schematics"));
        Files.writeString(actual.resolve("house.schem"), "schematic");
        Path link = tempDirectory.resolve("schematics-link");
        try {
            Files.createSymbolicLink(link, actual);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            assumeTrue(false, "Symbolic links are unavailable in this test environment.");
            return;
        }
        assertThrows(IOException.class, () -> SchematicFiles.list(link.toFile()));
        assertThrows(IOException.class, () ->
                SchematicFiles.resolve(link.toFile(), link.resolve("house.schem").toFile()));
    }

    @Test
    void rejectsSymbolicLinkAncestorsForResolveAndOpen() throws IOException {
        Path actual = Files.createDirectory(tempDirectory.resolve("actual-root"));
        Path schematic = Files.writeString(actual.resolve("house.schem"), "schematic");
        Path alias = tempDirectory.resolve("linked-parent");
        try {
            Files.createSymbolicLink(alias, actual);
        } catch (IOException | UnsupportedOperationException | SecurityException exception) {
            assumeTrue(false, "Symbolic links are unavailable in this test environment.");
            return;
        }

        assertThrows(IOException.class, () ->
                SchematicFiles.resolve(alias.toFile(), alias.resolve("house.schem").toFile()));
        assertThrows(IOException.class, () ->
                SchematicFiles.open(alias.resolve("house.schem").toFile()));
        assertEquals("schematic", Files.readString(schematic));
    }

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
