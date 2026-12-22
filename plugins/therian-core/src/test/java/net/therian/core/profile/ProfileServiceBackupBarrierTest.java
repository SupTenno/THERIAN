package net.therian.core.profile;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ProfileServiceBackupBarrierTest {
    @TempDir
    Path temporaryDirectory;

    @Test
    void backupBarrierFlushesProfilesAndRejectsConcurrentMutations() throws Exception {
        UUID playerId = UUID.randomUUID();
        ProfileService profiles = new ProfileService(
                new ProfileStorage(temporaryDirectory.resolve("players"))
        );
        try {
            profiles.load(playerId, "BackupTester").get(5, TimeUnit.SECONDS);
            ProfileService.BackupBarrier barrier =
                    profiles.beginBackupBarrier().get(5, TimeUnit.SECONDS);
            try (barrier) {
                assertTrue(profiles.isBackupBarrierActive());
                assertTrue(Files.isRegularFile(
                        temporaryDirectory.resolve("players").resolve(playerId + ".properties")
                ));
                assertThrows(ExecutionException.class, () ->
                        profiles.addExperience(playerId, "BackupTester", 10)
                                .get(5, TimeUnit.SECONDS)
                );
                assertThrows(ExecutionException.class, () ->
                        profiles.beginBackupBarrier().get(5, TimeUnit.SECONDS)
                );
            }
            assertFalse(profiles.isBackupBarrierActive());
            profiles.addExperience(playerId, "BackupTester", 10).get(5, TimeUnit.SECONDS);
        } finally {
            profiles.close();
        }
    }
}
