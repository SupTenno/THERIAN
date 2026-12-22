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
import java.util.List;
import java.util.Objects;
import java.util.stream.Stream;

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

    static Path resolveWorldFolder(Path worldContainer, String worldName) throws IOException {
        if (worldContainer == null || worldName == null || worldName.isBlank()
                || worldName.equals(".") || worldName.equals("..")
                || worldName.contains("/") || worldName.indexOf('\\') >= 0) {
            throw new IOException("Invalid WorldGen world name or container path");
        }
        Path relative;
        try {
            relative = Path.of(worldName);
        } catch (java.nio.file.InvalidPathException exception) {
            throw new IOException("Invalid WorldGen world name", exception);
        }
        if (relative.isAbsolute() || relative.getNameCount() != 1) {
            throw new IOException("WorldGen world name must be a single folder name");
        }

        TerrainBundlePathSafety.rejectSymbolicLinks(worldContainer);
        Path root = worldContainer.toAbsolutePath().normalize();
        Path folder = root.resolve(relative).normalize();
        if (!root.equals(folder.getParent())) {
            throw new IOException("WorldGen world folder escapes the server world container");
        }
        TerrainBundlePathSafety.rejectSymbolicLinks(folder);
        return folder;
    }

    static void verifyOrCreate(Path worldFolder, byte[] digest) throws IOException {
        if (digest == null || digest.length != 32) {
            throw new IOException("Terrain bundle digest must contain exactly 32 bytes");
        }
        BasicFileAttributes directoryAttributes = verifyWorldFolder(worldFolder);

        Path pin = worldFolder.resolve(FILE_NAME);
        String expected = HexFormat.of().formatHex(digest) + "\n";
        if (Files.exists(pin, LinkOption.NOFOLLOW_LINKS)) {
            verifyExistingPin(pin, expected);
            verifyWorldFolderUnchanged(worldFolder, directoryAttributes);
            return;
        }

        // Never attach a new bundle identity to a world that already contains
        // chunks. Their terrain may have been generated from a different bundle.
        rejectExistingChunkStorage(worldFolder);
        publishPin(worldFolder, pin, expected, directoryAttributes);
        verifyExistingPin(pin, expected);
        verifyWorldFolderUnchanged(worldFolder, directoryAttributes);
    }

    /**
     * Writes and fsyncs a complete temporary file, then publishes its contents
     * using an exclusive hard-link creation. A crash cannot expose a partially
     * written final pin, and concurrent initializers cannot replace one another.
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
                // Once the final hard link exists, a leftover temporary name is harmless.
                if (!published && !Files.exists(pin, LinkOption.NOFOLLOW_LINKS)) {
                    throw cleanupFailure;
                }
            }
        }
    }

    private static void rejectExistingChunkStorage(Path worldFolder) throws IOException {
        for (String directoryName : List.of("region", "entities", "poi")) {
            Path storage = worldFolder.resolve(directoryName);
            if (!Files.exists(storage, LinkOption.NOFOLLOW_LINKS)) {
                continue;
            }
            TerrainBundlePathSafety.rejectSymbolicLinks(storage);
            BasicFileAttributes attributes = Files.readAttributes(
                    storage, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
            if (!attributes.isDirectory() || attributes.isSymbolicLink()) {
                throw new IOException("World chunk storage path is not a regular directory: " + storage);
            }
            try (Stream<Path> entries = Files.list(storage)) {
                if (entries.findAny().isPresent()) {
                    throw new IOException("World already contains chunk storage without a THERIAN bundle pin: "
                            + storage + "; refusing to mix terrain generations");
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

    static boolean isSameWorldFolder(Path worldFolder, BasicFileAttributes expectedAttributes) throws IOException {
        return sameDirectoryIdentity(expectedAttributes, verifyWorldFolder(worldFolder));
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
