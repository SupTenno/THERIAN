package net.therian.worldgen;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.abort;

class TerrainBundleIntegrityTest {
    @TempDir
    Path directory;

    @Test
    void readsExpectedDigestFromMatchingSidecar() throws Exception {
        Path bundle = writeValidPair();
        byte[] expected = MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(bundle));

        assertArrayEquals(expected, TerrainBundleIntegrity.readExpectedDigest(bundle));
    }

    @Test
    void rejectsSidecarWithWrongFilename() throws Exception {
        Path bundle = writeValidPair();
        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        Files.writeString(checksum, sha256(bundle) + "  another.bundle\n", StandardCharsets.UTF_8);

        assertThrows(IOException.class, () -> TerrainBundleIntegrity.readExpectedDigest(bundle));
    }

    @Test
    void rejectsMissingOrMalformedSidecar() throws Exception {
        Path bundle = directory.resolve("terrain.bundle");
        Files.writeString(bundle, "terrain", StandardCharsets.UTF_8);
        assertThrows(IOException.class, () -> TerrainBundleIntegrity.readExpectedDigest(bundle));

        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        Files.writeString(checksum, "not-a-checksum\n", StandardCharsets.UTF_8);
        assertThrows(IOException.class, () -> TerrainBundleIntegrity.readExpectedDigest(bundle));
    }

    @Test
    void rejectsOversizedChecksumSidecar() throws Exception {
        Path bundle = writeValidPair();
        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        Files.writeString(checksum, "x".repeat(257), StandardCharsets.UTF_8);

        assertThrows(IOException.class, () -> TerrainBundleIntegrity.readExpectedDigest(bundle));
    }

    @Test
    void acceptsChecksumSidecarAtTheExactSizeLimit() throws Exception {
        String longName = "b".repeat(189);
        Path bundle = directory.resolve(longName);
        Files.writeString(bundle, "payload", StandardCharsets.UTF_8);
        String sidecar = sha256(bundle) + "  " + bundle.getFileName() + "\n";
        assertEquals(256, sidecar.getBytes(StandardCharsets.UTF_8).length);
        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        Files.writeString(checksum, sidecar, StandardCharsets.UTF_8);

        assertArrayEquals(MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(bundle)),
                TerrainBundleIntegrity.readExpectedDigest(bundle));
    }

    @Test
    void rejectsSymbolicLinkBundleAndChecksumPaths() throws Exception {
        Path bundle = writeValidPair();
        Path bundleLink = directory.resolve("linked.bundle");
        createSymlinkOrAbort(bundleLink, bundle);
        assertThrows(IOException.class, () -> TerrainBundleIntegrity.readExpectedDigest(bundleLink));

        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        Path realChecksum = directory.resolve("real.sha256");
        Files.copy(checksum, realChecksum);
        Files.delete(checksum);
        createSymlinkOrAbort(checksum, realChecksum);
        assertTrue(Files.isSymbolicLink(checksum));
        assertThrows(IOException.class, () -> TerrainBundleIntegrity.readExpectedDigest(bundle));
    }

    @Test
    void rejectsBundleAndSidecarInsideSymlinkedParentDirectory() throws Exception {
        Path realParent = Files.createDirectory(directory.resolve("real-parent"));
        Path realBundle = realParent.resolve("terrain.bundle");
        Files.writeString(realBundle, "payload", StandardCharsets.UTF_8);
        Files.writeString(realBundle.resolveSibling("terrain.bundle.sha256"),
                sha256(realBundle) + "  terrain.bundle\n", StandardCharsets.UTF_8);
        Path linkedParent = directory.resolve("linked-parent");
        createSymlinkOrAbort(linkedParent, realParent);

        assertThrows(IOException.class,
                () -> TerrainBundleIntegrity.readExpectedDigest(linkedParent.resolve("terrain.bundle")));
        assertThrows(IOException.class,
                () -> TerrainBundlePathSafety.rejectSymbolicLinks(
                        linkedParent.resolve("terrain.bundle.sha256")));
    }


    @Test
    void rejectsMalformedUtf8EvenWhenReplacementCharacterMatchesBundleName() throws Exception {
        String bundleName = "\uFFFDterrain.bundle";
        Path bundle;
        try {
            bundle = directory.resolve(bundleName);
            Files.writeString(bundle, "payload", StandardCharsets.UTF_8);
        } catch (IOException | java.nio.file.InvalidPathException | UnsupportedOperationException exception) {
            abort("The test file system cannot represent U+FFFD in a filename: " + exception.getMessage());
            return;
        }
        String expectedLine = sha256(bundle) + "  " + bundleName + "\n";

        ByteArrayOutputStream malformedSidecar = new ByteArrayOutputStream();
        malformedSidecar.write((sha256(bundle) + "  ").getBytes(StandardCharsets.US_ASCII));
        malformedSidecar.write(new byte[] {(byte) 0xC3});
        malformedSidecar.write(bundleName.substring(1).getBytes(StandardCharsets.UTF_8));
        malformedSidecar.write('\n');
        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        Files.write(checksum, malformedSidecar.toByteArray());

        assertEquals(expectedLine, new String(malformedSidecar.toByteArray(), StandardCharsets.UTF_8));
        assertThrows(IOException.class, () -> TerrainBundleIntegrity.readExpectedDigest(bundle));
    }

    @Test
    void rejectsChecksumWithAdditionalLinesOrTrailingText() throws Exception {
        Path bundle = writeValidPair();
        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        String validLine = sha256(bundle) + "  " + bundle.getFileName() + "\n";
        Files.writeString(checksum, validLine + "unexpected\n", StandardCharsets.US_ASCII);

        assertThrows(IOException.class,
                () -> TerrainBundleIntegrity.readExpectedDigest(bundle));
    }

    private Path writeValidPair() throws Exception {
        Path bundle = directory.resolve("terrain.bundle");
        Files.writeString(bundle, "valid terrain bundle bytes", StandardCharsets.UTF_8);
        Path checksum = bundle.resolveSibling(bundle.getFileName() + ".sha256");
        Files.writeString(checksum, sha256(bundle) + "  " + bundle.getFileName() + "\n",
                StandardCharsets.UTF_8);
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
