package net.therian.worldgen;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.charset.StandardCharsets;
import java.util.HexFormat;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Verifies the exported terrain bundle against its adjacent SHA-256 sidecar. */
final class TerrainBundleIntegrity {
    private static final Pattern CHECKSUM_LINE = Pattern.compile("([0-9a-f]{64})  ([^\\r\\n]+)\\R?");

    private TerrainBundleIntegrity() {}

    static byte[] readExpectedDigest(Path bundle) throws IOException {
        if (Files.isSymbolicLink(bundle)
                || !Files.isRegularFile(bundle, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Terrain bundle must be a regular non-symlink file");
        }

        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        if (Files.isSymbolicLink(checksum)
                || !Files.isRegularFile(checksum, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Terrain bundle SHA-256 sidecar is missing or unsafe");
        }
        if (Files.size(checksum) > 256) {
            throw new IOException("Terrain bundle SHA-256 sidecar is too large");
        }

        String checksumText = Files.readString(
                checksum, StandardCharsets.UTF_8, LinkOption.NOFOLLOW_LINKS);
        Matcher matcher = CHECKSUM_LINE.matcher(checksumText);
        if (!matcher.matches() || !matcher.group(2).equals(bundle.getFileName().toString())) {
            throw new IOException("Terrain bundle SHA-256 sidecar has an invalid format or filename");
        }
        return HexFormat.of().parseHex(matcher.group(1));
    }

}
