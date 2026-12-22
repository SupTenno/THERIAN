package net.therian.worldgen;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.HexFormat;

/**
 * Pins the terrain bundle version used to generate a world.
 *
 * Paper may resume a chunk between generation stages after a server restart.
 * Refusing a changed bundle prevents noise from one bundle being combined with
 * surface or bedrock generated from another bundle.
 */
final class TerrainBundlePin {
    private static final String FILE_NAME = "therian-worldgen.bundle.sha256";
    private static final int PIN_BYTES = 65;

    private TerrainBundlePin() {}

    static void verifyOrCreate(Path worldFolder, byte[] digest) throws IOException {
        if (digest == null || digest.length != 32) {
            throw new IOException("Terrain bundle digest must contain exactly 32 bytes");
        }
        if (Files.isSymbolicLink(worldFolder)
                || !Files.isDirectory(worldFolder, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("World folder must be an existing regular directory");
        }

        validateRegionDirectory(worldFolder);

        Path pin = worldFolder.resolve(FILE_NAME);
        String expected = HexFormat.of().formatHex(digest) + "\n";
        if (Files.exists(pin, LinkOption.NOFOLLOW_LINKS)) {
            verifyExistingPin(pin, expected);
            return;
        }

        rejectUnpinnedExistingChunks(worldFolder);

        Path temporaryPin = Files.createTempFile(worldFolder, "." + FILE_NAME + ".", ".tmp");
        try {
            try (var channel = java.nio.channels.FileChannel.open(
                    temporaryPin, StandardOpenOption.WRITE, StandardOpenOption.TRUNCATE_EXISTING)) {
                java.nio.ByteBuffer content = StandardCharsets.US_ASCII.encode(expected);
                while (content.hasRemaining()) {
                    channel.write(content);
                }
                channel.force(true);
            }
            try {
                Files.move(temporaryPin, pin);
            } catch (FileAlreadyExistsException exception) {
                verifyExistingPin(pin, expected);
            }
        } finally {
            Files.deleteIfExists(temporaryPin);
        }
    }

    private static void validateRegionDirectory(Path worldFolder) throws IOException {
        Path regionDirectory = worldFolder.resolve("region");
        if (Files.exists(regionDirectory, LinkOption.NOFOLLOW_LINKS)
                && (Files.isSymbolicLink(regionDirectory)
                || !Files.isDirectory(regionDirectory, LinkOption.NOFOLLOW_LINKS))) {
            throw new IOException("World has an unsafe region storage path");
        }
    }

    private static void rejectUnpinnedExistingChunks(Path worldFolder) throws IOException {
        Path regionDirectory = worldFolder.resolve("region");
        if (!Files.exists(regionDirectory, LinkOption.NOFOLLOW_LINKS)) {
            return;
        }
        try (var entries = Files.newDirectoryStream(regionDirectory)) {
            if (entries.iterator().hasNext()) {
                throw new IOException("World already contains region data but has no THERIAN bundle pin; "
                        + "refusing to mix chunks generated from different terrain bundles");
            }
        }
    }

    private static void verifyExistingPin(Path pin, String expected) throws IOException {
        if (Files.isSymbolicLink(pin)
                || !Files.isRegularFile(pin, LinkOption.NOFOLLOW_LINKS)
                || Files.size(pin) != PIN_BYTES) {
            throw new IOException("Terrain bundle pin is missing, unsafe or malformed");
        }
        String actual = Files.readString(pin, StandardCharsets.US_ASCII, LinkOption.NOFOLLOW_LINKS);
        if (!expected.equals(actual)) {
            throw new IOException("Terrain bundle SHA-256 differs from the version pinned to this world; "
                    + "refusing mixed-generation chunks");
        }
    }
}
