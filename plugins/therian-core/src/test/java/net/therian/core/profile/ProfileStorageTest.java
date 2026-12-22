package net.therian.core.profile;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class ProfileStorageTest {
    @TempDir
    Path directory;

    @Test
    void savesAndLoadsProfile() throws IOException {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile original = PlayerProfile.create(playerId, "FirstName").addExperience(135);

        storage.save(original);
        PlayerProfile loaded = storage.load(playerId, "LatestName");

        assertEquals(playerId, loaded.playerId());
        assertEquals("LatestName", loaded.playerName());
        assertEquals(original.level(), loaded.level());
        assertEquals(original.experience(), loaded.experience());
        assertEquals(original.strength(), loaded.strength());
        assertEquals(original.vitality(), loaded.vitality());
        assertEquals(original.agility(), loaded.agility());
        assertEquals(original.intelligence(), loaded.intelligence());
    }

    @Test
    void loadsSchemaOneProfileAndWritesSchemaTwoOnNextSave() throws IOException {
        UUID playerId = UUID.randomUUID();
        Path primary = directory.resolve(playerId + ".properties");
        Files.createDirectories(directory);
        Files.writeString(primary, legacyProfile(playerId, 3, 125, 7, 8, 9, 10));

        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile loaded = storage.load(playerId, "ReturningPlayer");

        assertEquals(3, loaded.level());
        assertEquals(125, loaded.experience());
        assertEquals(7, loaded.strength());
        assertEquals(8, loaded.vitality());
        assertEquals(9, loaded.agility());
        assertEquals(10, loaded.intelligence());
        assertTrue(loaded.learnedSkills().isEmpty());
        assertTrue(loaded.weaponMastery().isEmpty());
        assertTrue(Files.readString(primary).contains("schema=1"),
                "A read-only load must not silently rewrite the legacy file");

        storage.save(loaded);

        String migrated = Files.readString(primary);
        assertTrue(migrated.contains("schema=2"));
        assertTrue(migrated.contains("skills="));
        assertTrue(migrated.contains("weapon_mastery="));
        assertEquals(loaded, storage.load(playerId, "ReturningPlayer"));
    }

    @Test
    void restoresLegacyBackupAndAllowsItToBeMigratedOnSave() throws IOException {
        UUID playerId = UUID.randomUUID();
        Path primary = directory.resolve(playerId + ".properties");
        Path backup = directory.resolve(playerId + ".properties.bak");
        Files.createDirectories(directory);
        Files.writeString(backup, legacyProfile(playerId, 2, 75, 6, 7, 8, 9));
        Files.writeString(primary, "corrupted primary");

        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile recovered = storage.load(playerId, "ReturningPlayer");

        assertEquals(2, recovered.level());
        assertEquals(75, recovered.experience());
        assertTrue(Files.readString(primary).contains("schema=1"));

        storage.save(recovered);

        assertTrue(Files.readString(primary).contains("schema=2"));
        assertEquals(recovered, storage.load(playerId, "ReturningPlayer"));
    }

    private static String legacyProfile(UUID playerId, int level, long experience,
                                        int strength, int vitality, int agility, int intelligence) {
        return "schema=1\\n"
                + "uuid=" + playerId + "\\n"
                + "name=LegacyPlayer\\n"
                + "level=" + level + "\\n"
                + "experience=" + experience + "\\n"
                + "strength=" + strength + "\\n"
                + "vitality=" + vitality + "\\n"
                + "agility=" + agility + "\\n"
                + "intelligence=" + intelligence + "\\n";
    }

    @Test
    void createsAndPersistsANewStorageDirectory() throws IOException {
        UUID playerId = UUID.randomUUID();
        Path newDirectory = directory.resolve("profiles");
        ProfileStorage storage = new ProfileStorage(newDirectory);
        PlayerProfile profile = PlayerProfile.create(playerId, "Adventurer").addExperience(10);

        storage.save(profile);

        assertTrue(Files.isDirectory(newDirectory));
        assertEquals(profile, storage.load(playerId, "Adventurer"));
    }

    @Test
    void missingProfileCreatesDefaults() throws IOException {
        UUID playerId = UUID.randomUUID();

        PlayerProfile profile = new ProfileStorage(directory).load(playerId, "NewPlayer");

        assertEquals(PlayerProfile.create(playerId, "NewPlayer"), profile);
    }


    @Test
    void restoresLastGoodBackupWhenPrimaryProfileIsCorrupted() throws IOException {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile original = PlayerProfile.create(playerId, "Adventurer");
        storage.save(original);
        storage.save(original.addExperience(25));

        Files.writeString(directory.resolve(playerId + ".properties"), "broken profile data");

        PlayerProfile recovered = storage.load(playerId, "Adventurer");

        assertEquals(0, recovered.experience());
        assertEquals(original.level(), recovered.level());
        assertEquals(original.experience(), recovered.experience());
        assertEquals(recovered, storage.load(playerId, "Adventurer"));
    }

    @Test
    void saveNeverOverwritesUnsupportedSchemaEvenWhenBackupExists() throws IOException {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile original = PlayerProfile.create(playerId, "Adventurer");
        storage.save(original);
        storage.save(original.addExperience(25));

        Path primary = directory.resolve(playerId + ".properties");
        Path backup = directory.resolve(playerId + ".properties.bak");
        String backupBefore = Files.readString(backup);
        String unsupported = Files.readString(primary).replace("schema=2", "schema=99");
        Files.writeString(primary, unsupported);

        assertThrows(IOException.class,
                () -> storage.save(original.addExperience(50)));

        assertEquals(unsupported, Files.readString(primary));
        assertEquals(backupBefore, Files.readString(backup));
    }

    @Test
    void saveRefusesToReplaceDamagedPrimaryWhenBackupIsAlsoDamaged() throws IOException {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile original = PlayerProfile.create(playerId, "Adventurer");
        storage.save(original);
        storage.save(original.addExperience(25));

        Path primary = directory.resolve(playerId + ".properties");
        Path backup = directory.resolve(playerId + ".properties.bak");
        Files.writeString(primary, "broken primary");
        Files.writeString(backup, "broken backup");

        assertThrows(IOException.class,
                () -> storage.save(original.addExperience(50)));

        assertEquals("broken primary", Files.readString(primary));
        assertEquals("broken backup", Files.readString(backup));
    }

    @Test
    void doesNotReplaceValidPrimaryWhenBackupRefreshFails() throws IOException {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile original = PlayerProfile.create(playerId, "Adventurer");
        storage.save(original);
        storage.save(original.addExperience(25));

        Path primary = directory.resolve(playerId + ".properties");
        Path backup = directory.resolve(playerId + ".properties.bak");
        String primaryBefore = Files.readString(primary);
        Files.delete(backup);
        Files.createDirectory(backup);
        Path blocker = backup.resolve("blocker");
        Files.writeString(blocker, "keep this directory in place");

        assertThrows(IOException.class,
                () -> storage.save(original.addExperience(50)));

        assertEquals(primaryBefore, Files.readString(primary));
        assertTrue(Files.isDirectory(backup));
        assertEquals("keep this directory in place", Files.readString(blocker));
    }

    @Test
    void ignoresStaleRestoreTemporaryPathWhenRecoveringBackup() throws IOException {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile original = PlayerProfile.create(playerId, "Adventurer");
        storage.save(original);
        storage.save(original.addExperience(25));

        Path primary = directory.resolve(playerId + ".properties");
        Path staleRestorePath = directory.resolve(playerId + ".properties.restore.tmp");
        Files.writeString(primary, "corrupted");
        Files.createDirectory(staleRestorePath);
        Files.writeString(staleRestorePath.resolve("marker"), "leave untouched");

        PlayerProfile recovered = storage.load(playerId, "Adventurer");

        assertEquals(original, recovered);
        assertEquals("leave untouched", Files.readString(staleRestorePath.resolve("marker")));
        assertEquals(original, storage.load(playerId, "Adventurer"));
    }

    @Test
    void ignoresStaleDeterministicBackupTemporaryPath() throws IOException {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile original = PlayerProfile.create(playerId, "Adventurer");
        storage.save(original);
        storage.save(original.addExperience(25));

        Path staleTemporary = directory.resolve(playerId + ".properties.bak.tmp");
        Files.createDirectory(staleTemporary);
        Files.writeString(staleTemporary.resolve("marker"), "leave untouched");

        storage.save(original.addExperience(50));

        assertEquals(50, storage.load(playerId, "Adventurer").experience());
        assertEquals("leave untouched", Files.readString(staleTemporary.resolve("marker")));

        Path primary = directory.resolve(playerId + ".properties");
        Files.writeString(primary, "corrupted");
        assertEquals(25, storage.load(playerId, "Adventurer").experience());
    }

    @Test
    void rejectsOversizedProfileFileBeforeLoadingProperties() throws IOException {
        UUID playerId = UUID.randomUUID();
        Files.createDirectories(directory);
        Files.writeString(directory.resolve(playerId + ".properties"),
                "x".repeat(1024 * 1024 + 1));

        assertThrows(IOException.class,
                () -> new ProfileStorage(directory).load(playerId, "Player"));
    }

    @Test
    void recoversFromOversizedPrimaryUsingLastGoodBackup() throws IOException {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile original = PlayerProfile.create(playerId, "Player");
        storage.save(original);
        storage.save(original.addExperience(25));

        Files.writeString(directory.resolve(playerId + ".properties"),
                "x".repeat(1024 * 1024 + 1));

        assertEquals(original, storage.load(playerId, "Player"));
        assertEquals(original, storage.load(playerId, "Player"));
    }

    @Test
    void rejectsUnsupportedSchema() throws IOException {
        UUID playerId = UUID.randomUUID();
        Files.createDirectories(directory);
        Files.writeString(directory.resolve(playerId + ".properties"),
                "schema=99\nuuid=" + playerId + "\n");

        assertThrows(IOException.class,
                () -> new ProfileStorage(directory).load(playerId, "Player"));
    }

    @Test
    void rejectsSymlinkStorageDirectoryForLoadAndSave() throws IOException {
        Path realDirectory = directory.resolve("real-profiles");
        Files.createDirectories(realDirectory);
        Path linkedDirectory = directory.resolve("linked-profiles");
        createSymlinkOrAbort(linkedDirectory, realDirectory);

        ProfileStorage storage = new ProfileStorage(linkedDirectory);
        assertThrows(IOException.class, () -> storage.load(UUID.randomUUID(), "Player"));
        assertThrows(IOException.class,
                () -> storage.save(PlayerProfile.create(UUID.randomUUID(), "Player")));
    }

    @Test
    void rejectsSymlinkPrimaryAndBackupWithoutReadingOrReplacingTargets() throws IOException {
        UUID playerId = UUID.randomUUID();
        Path externalProfile = directory.resolve("external-profile.properties");
        Path externalBackup = directory.resolve("external-backup.properties");
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile profile = PlayerProfile.create(playerId, "Player");
        storage.save(profile);
        Files.writeString(externalProfile, Files.readString(directory.resolve(playerId + ".properties")));
        Files.writeString(externalBackup, "external data must stay untouched");

        Path primary = directory.resolve(playerId + ".properties");
        Files.delete(primary);
        createSymlinkOrAbort(primary, externalProfile);

        assertThrows(IOException.class, () -> storage.load(playerId, "Player"));
        assertThrows(IOException.class, () -> storage.save(profile.addExperience(10)));
        assertEquals("external data must stay untouched", Files.readString(externalBackup));

        Files.delete(primary);
        Path backup = directory.resolve(playerId + ".properties.bak");
        createSymlinkOrAbort(backup, externalBackup);
        assertThrows(IOException.class, () -> storage.load(playerId, "Player"));
        assertThrows(IOException.class, () -> storage.save(profile.addExperience(10)));
        assertEquals("external data must stay untouched", Files.readString(externalBackup));
    }

    private static void createSymlinkOrAbort(Path link, Path target) throws IOException {
        try {
            Files.createSymbolicLink(link, target);
        } catch (UnsupportedOperationException | SecurityException | IOException exception) {
            org.junit.jupiter.api.Assumptions.assumeTrue(false,
                    "Symbolic links are unavailable in this test environment: " + exception.getMessage());
            return;
        }
        assertTrue(Files.isSymbolicLink(link));
    }
}
