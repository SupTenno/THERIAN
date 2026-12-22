package net.therian.worldgen;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class TerrainBundlePinTest {
    @TempDir
    Path directory;

    @Test
    void createsWorldPinAndAcceptsSameBundleAfterRestart() throws Exception {
        byte[] digest = digest("bundle-v1");

        TerrainBundlePin.verifyOrCreate(directory, digest);
        TerrainBundlePin.verifyOrCreate(directory, digest);

        Path pin = directory.resolve("therian-worldgen.bundle.sha256");
        assertTrue(Files.isRegularFile(pin));
        assertEquals(java.util.HexFormat.of().formatHex(digest) + "\n",
                Files.readString(pin, StandardCharsets.US_ASCII));
    }

    @Test
    void rejectsChangedBundleForAnExistingWorld() throws Exception {
        TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1"));

        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v2")));
    }

    @Test
    void rejectsMalformedDigestAndUnsafePinFile() throws Exception {
        assertThrows(IOException.class, () -> TerrainBundlePin.verifyOrCreate(directory, new byte[31]));

        Path pin = directory.resolve("therian-worldgen.bundle.sha256");
        Files.writeString(pin, "invalid", StandardCharsets.US_ASCII);
        assertThrows(IOException.class,
                () -> TerrainBundlePin.verifyOrCreate(directory, digest("bundle-v1")));
    }

    private static byte[] digest(String value) throws Exception {
        return MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8));
    }
}
