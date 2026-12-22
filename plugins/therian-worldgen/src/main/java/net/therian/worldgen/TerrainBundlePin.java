package net.therian.worldgen;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.HexFormat;
import java.util.Objects;

/**
 * Pins the terrain bundle version used to generate a world.
 *
 * Paper may resume a chunk between generation stages after a server restart.
 * Refusing a changed bundle prevents noise from one bundle being combined with
 * surface or bedrock generated from another bundle.
 */
final class TerrainBundlePin {
    private static final String FILE_NAME = "therian-worldgen.bundle.sha256";
    private static final String TEMP_PREFIX = ".therian-worldgen-pin-";
    private static final int PIN_BYTES = 65;

    private TerrainBundlePin() {}

    static void verifyOrCreate(Path worldFolder, byte[] digest) throws IOException {
        if (digest == null || digest.length != 32) {
            throw new IOException("Terrain bundle digest must contain exactly 32 bytes");
        }
        BasicFileAttributes directoryAttributes = verifyWorldFolder(worldFolder);
        validateWorldStorageDirectories(worldFolder);

        Path pin = worldFolder.resolve(FILE_NAME);
        String expected = HexFormat.of().formatHex(digest) + "\n";
        if (Files.exists(pin, LinkOption.NOFOLLOW_LINKS)) {
            verifyExistingPin(pin, expected);
            verifyWorldFolderUnchanged(worldFolder, directoryAttributes);
            return;
        }

        rejectUnpinnedExistingChunks(worldFolder);

        publishPin(worldFolder, pin, expected, directoryAttributes);
        verifyExistingPin(pin, expected);
        verifyWorldFolderUnchanged(worldFolder, directoryAttributes);
    }

    /**
     * Writes and fsyncs a complete temporary file, then publishes its contents
     * using an exclusive hard-link creation. Unlike writing directly to the
     * final path, a crash cannot expose a partially written pin. createLink()
     * also fails if another server process has already published the target.
     */
    private static void publishPin(
            Path worldFolder,
            Path pin,
            String expected,
            BasicFileAttributes directoryAttributes
    ) throws IOException {
        Path temporary = Files.createTempFile(worldFolder, TEMP_PREFIX, ".tmp");
        boolean published = false;
        try {
            byte[] bytes = expected.getBytes(StandardCharsets.US_ASCII);
            try (FileChannel channel = FileChannel.open(
                    temporary, StandardOpenOption.WRITE, StandardOpenOption.TRUNCATE_EXISTING,
                    LinkOption.NOFOLLOW_LINKS)) {
                ByteBuffer buffer = ByteBuffer.wrap(bytes);
                TerrainBundleChannelIo.writeFully(channel, buffer, "Terrain bundle pin");
                channel.force(true);
            }

            verifyWorldFolderUnchanged(worldFolder, directoryAttributes);
            try {
                Files.createLink(pin, temporary);
                published = true;
            } catch (FileAlreadyExistsException exception) {
                // Another concurrent initializer won. Only accept its exact digest.
                verifyExistingPin(pin, expected);
            } catch (UnsupportedOperationException | SecurityException exception) {
                throw new IOException(
                        "File system must support exclusive hard-link creation for a crash-safe world pin",
                        exception);
            }
        } finally {
            try {
                Files.deleteIfExists(temporary);
            } catch (IOException cleanupFailure) {
                // Once the final hard link exists, a leftover temp name is harmless.
                // Do not report a false pin failure after successful publication.
                if (!published && !Files.exists(pin, LinkOption.NOFOLLOW_LINKS)) {
                    throw cleanupFailure;
                }
            }
        }
    }

    private static final java.util.List<String> WORLD_STORAGE_DIRECTORIES =
            java.util.List.of("region", "entities", "poi");

    private static void validateWorldStorageDirectories(Path worldFolder) throws IOException {
        for (String directoryName : WORLD_STORAGE_DIRECTORIES) {
            Path storageDirectory = worldFolder.resolve(directoryName);
            if (Files.exists(storageDirectory, LinkOption.NOFOLLOW_LINKS)
                    && (Files.isSymbolicLink(storageDirectory)
                    || !Files.isDirectory(storageDirectory, LinkOption.NOFOLLOW_LINKS))) {
                throw new IOException("World has an unsafe " + directoryName + " storage path");
            }
        }
    }

    private static void rejectUnpinnedExistingChunks(Path worldFolder) throws IOException {
        for (String directoryName : WORLD_STORAGE_DIRECTORIES) {
            Path storageDirectory = worldFolder.resolve(directoryName);
            if (!Files.exists(storageDirectory, LinkOption.NOFOLLOW_LINKS)) {
                continue;
            }
            if (Files.isSymbolicLink(storageDirectory)
                    || !Files.isDirectory(storageDirectory, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("Unpinned world has an unsafe " + directoryName + " storage path");
            }
            try (var entries = Files.newDirectoryStream(storageDirectory)) {
                if (entries.iterator().hasNext()) {
                    throw new IOException("World already contains " + directoryName
                            + " data but has no THERIAN bundle pin; refusing to mix world data");
                }
            }
        }
    }

    private static void verifyExistingPin(Path pin, String expected) throws IOException {
        TerrainBundlePathSafety.rejectSymbolicLinks(pin);
        BasicFileAttributes attributes = Files.readAttributes(
                pin, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
        if (!attributes.isRegularFile() || attributes.isSymbolicLink()
                || attributes.size() != PIN_BYTES) {
            throw new IOException("Terrain bundle pin is missing, unsafe or malformed");
        }

        byte[] actualBytes = new byte[PIN_BYTES];
        try (FileChannel channel = FileChannel.open(
                pin, StandardOpenOption.READ, LinkOption.NOFOLLOW_LINKS)) {
            if (channel.size() != PIN_BYTES) {
                throw new IOException("Terrain bundle pin changed while it was being opened");
            }
            ByteBuffer buffer = ByteBuffer.wrap(actualBytes);
            TerrainBundleChannelIo.readFully(channel, buffer, "Terrain bundle pin");
            if (channel.size() != PIN_BYTES) {
                throw new IOException("Terrain bundle pin changed while it was being read");
            }
        }

        String actual = new String(actualBytes, StandardCharsets.US_ASCII);
        if (!expected.equals(actual)) {
            throw new IOException("Terrain bundle SHA-256 differs from the version pinned to this world; "
                    + "refusing mixed-generation chunks");
        }
    }

    private static BasicFileAttributes verifyWorldFolder(Path worldFolder) throws IOException {
        TerrainBundlePathSafety.rejectSymbolicLinks(worldFolder);
        BasicFileAttributes attributes = Files.readAttributes(
                worldFolder, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
        if (!attributes.isDirectory() || attributes.isSymbolicLink()) {
            throw new IOException("World folder must be an existing regular directory");
        }
        return attributes;
    }

    private static void verifyWorldFolderUnchanged(
            Path worldFolder,
            BasicFileAttributes expectedAttributes
    ) throws IOException {
        BasicFileAttributes actualAttributes = verifyWorldFolder(worldFolder);
        if (!sameDirectoryIdentity(expectedAttributes, actualAttributes)) {
            throw new IOException("World folder was replaced while publishing its terrain bundle pin");
        }
    }

    static boolean sameDirectoryIdentity(
            BasicFileAttributes expected,
            BasicFileAttributes actual
    ) {
        if (!expected.isDirectory() || !actual.isDirectory()
                || actual.isSymbolicLink()) {
            return false;
        }
        Object expectedKey = expected.fileKey();
        Object actualKey = actual.fileKey();
        if (expectedKey != null || actualKey != null) {
            return Objects.equals(expectedKey, actualKey);
        }
        // Some file systems do not expose directory file keys. Use creation time
        // as a conservative identity fallback instead of silently skipping the check.
        return expected.creationTime().equals(actual.creationTime());
    }
}
