package net.therian.worldgen;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Verifies the exported terrain bundle against its adjacent SHA-256 sidecar. */
final class TerrainBundleIntegrity {
    private static final int MAX_CHECKSUM_BYTES = 256;
    private static final Pattern CHECKSUM_LINE = Pattern.compile("([0-9a-f]{64})  ([^\\r\\n]+)\\R?");

    private TerrainBundleIntegrity() {}

    static byte[] readExpectedDigest(Path bundle) throws IOException {
        TerrainBundlePathSafety.rejectSymbolicLinks(bundle);
        if (Files.isSymbolicLink(bundle)
                || !Files.isRegularFile(bundle, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Terrain bundle must be a regular non-symlink file");
        }

        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        TerrainBundlePathSafety.rejectSymbolicLinks(checksum);
        byte[] checksumBytes = readBoundedChecksum(checksum);
        String checksumText = decodeStrictUtf8(checksumBytes);
        Matcher matcher = CHECKSUM_LINE.matcher(checksumText);
        if (!matcher.matches() || !matcher.group(2).equals(bundle.getFileName().toString())) {
            throw new IOException("Terrain bundle SHA-256 sidecar has an invalid format or filename");
        }
        return HexFormat.of().parseHex(matcher.group(1));
    }

    private static String decodeStrictUtf8(byte[] bytes) throws IOException {
        try {
            return StandardCharsets.UTF_8.newDecoder()
                    .onMalformedInput(CodingErrorAction.REPORT)
                    .onUnmappableCharacter(CodingErrorAction.REPORT)
                    .decode(ByteBuffer.wrap(bytes))
                    .toString();
        } catch (CharacterCodingException exception) {
            throw new IOException("Terrain bundle SHA-256 sidecar is not valid UTF-8", exception);
        }
    }

    /**
     * Opens the sidecar once without following a final symlink and never reads
     * more than MAX_CHECKSUM_BYTES + 1 bytes, even if the path is replaced or
     * grows after the initial metadata check.
     */
    private static byte[] readBoundedChecksum(Path checksum) throws IOException {
        BasicFileAttributes attributes = Files.readAttributes(
                checksum, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
        if (!attributes.isRegularFile() || attributes.isSymbolicLink()) {
            throw new IOException("Terrain bundle SHA-256 sidecar is missing or unsafe");
        }
        if (attributes.size() > MAX_CHECKSUM_BYTES) {
            throw new IOException("Terrain bundle SHA-256 sidecar is too large");
        }

        try (FileChannel channel = FileChannel.open(
                checksum, StandardOpenOption.READ, LinkOption.NOFOLLOW_LINKS)) {
            long openedSize = channel.size();
            if (openedSize > MAX_CHECKSUM_BYTES) {
                throw new IOException("Terrain bundle SHA-256 sidecar is too large");
            }

            ByteBuffer buffer = ByteBuffer.allocate(MAX_CHECKSUM_BYTES + 1);
            int bytesRead = TerrainBundleChannelIo.readUntilEofOrFull(
                    channel, buffer, "Terrain bundle SHA-256 sidecar");

            if (bytesRead > MAX_CHECKSUM_BYTES || channel.size() != bytesRead) {
                throw new IOException("Terrain bundle SHA-256 sidecar changed or exceeded its size limit");
            }
            return Arrays.copyOf(buffer.array(), bytesRead);
        }
    }
}
