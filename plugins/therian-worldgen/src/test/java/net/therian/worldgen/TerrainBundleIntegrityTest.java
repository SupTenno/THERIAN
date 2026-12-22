package net.therian.worldgen;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.abort;

class TerrainBundleIntegrityTest {
    @TempDir
    Path directory;

    @Test
    void acceptsBundleWithMatchingSha256Sidecar() throws Exception {
        Path bundle = writeValidPair();
        TerrainBundleIntegrity.verify(bundle);
    }

    @Test
    void rejectsBundleChangedAfterExport() throws Exception {
        Path bundle = writeValidPair();
        Files.write(bundle, "modified terrain".getBytes(StandardCharsets.UTF_8));

        assertThrows(IOException.class, () -> TerrainBundleIntegrity.verify(bundle));
    }

    @Test
    void rejectsSidecarWithWrongFilename() throws Exception {
        Path bundle = writeValidPair();
        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        String digest = sha256(bundle);
        Files.writeString(checksum, digest + "  another.bundle\n", StandardCharsets.US_ASCII);

        assertThrows(IOException.class, () -> TerrainBundleIntegrity.verify(bundle));
    }

    @Test
    void rejectsMissingOrMalformedSidecar() throws Exception {
        Path bundle = directory.resolve("terrain.bundle");
        Files.writeString(bundle, "terrain", StandardCharsets.UTF_8);
        assertThrows(IOException.class, () -> TerrainBundleIntegrity.verify(bundle));

        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        Files.writeString(checksum, "not-a-checksum\n", StandardCharsets.US_ASCII);
        assertThrows(IOException.class, () -> TerrainBundleIntegrity.verify(bundle));
    }

    @Test
    void rejectsSymbolicLinkChecksumSidecar() throws Exception {
        Path bundle = writeValidPair();
        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        Path realChecksum = directory.resolve("real.sha256");
        Files.copy(checksum, realChecksum);
        Files.delete(checksum);
        createSymlinkOrAbort(checksum, realChecksum);

        assertTrue(Files.isSymbolicLink(checksum));
        assertThrows(IOException.class, () -> TerrainBundleIntegrity.verify(bundle));
    }

    private Path writeValidPair() throws Exception {
        Path bundle = directory.resolve("terrain.bundle");
        Files.writeString(bundle, "valid terrain bundle bytes", StandardCharsets.UTF_8);
        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        Files.writeString(checksum, sha256(bundle) + "  " + bundle.getFileName() + "\n",
                StandardCharsets.US_ASCII);
        return bundle;
    }

    private static String sha256(Path path) throws Exception {
        return java.util.HexFormat.of().formatHex(
                MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(path)));
    }

    private static void createSymlinkOrAbort(Path link, Path target) throws IOException {
        try {
            Files.createSymbolicLink(link, target);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            abort("Symbolic links are unavailable in this test environment: " + exception.getMessage());
        }
        assertTrue(Files.isSymbolicLink(link));
    }
}
