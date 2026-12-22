package net.therian.core.profile;

import org.junit.jupiter.api.Assumptions;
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
        String unsupported = Files.readString(primary).replace("schema=3", "schema=99");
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
    void migratesSchemaV2AndPreservesSkillsAndMastery() throws IOException {
        UUID id = UUID.randomUUID();
        Files.createDirectories(directory);
        Files.writeString(directory.resolve(id + ".properties"),
                "schema=2\n" + "uuid=" + id + "\n" + "name=OldName\n"
                + "level=2\n" + "experience=10\n" + "strength=7\n"
                + "vitality=8\n" + "agility=9\n" + "intelligence=10\n"
                + "skills=therian:warrior/power_strike\n" + "weapon_mastery=therian:sword=12\n");
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile loaded = storage.load(id, "CurrentName");
        assertEquals(0, loaded.unspentAttributePoints());
        assertTrue(loaded.learnedSkills().contains("therian:warrior/power_strike"));
        assertEquals(12, loaded.weaponMastery().get("therian:sword"));
        storage.save(loaded);
        assertTrue(Files.readString(directory.resolve(id + ".properties")).contains("unspent_attribute_points=0"));
    }


    @Test
    void migratesSchemaV1WithDefaultSkillsMasteryAndAttributePoints() throws IOException {
        UUID id = UUID.randomUUID();
        Files.createDirectories(directory);
        Files.writeString(directory.resolve(id + ".properties"),
                "schema=1\n" + "uuid=" + id + "\n" + "name=Legacy\n"
                        + "level=3\n" + "experience=20\n" + "strength=11\n"
                        + "vitality=12\n" + "agility=13\n" + "intelligence=14\n");

        PlayerProfile loaded = new ProfileStorage(directory).load(id, "Legacy");

        assertEquals(11, loaded.strength());
        assertEquals(12, loaded.vitality());
        assertEquals(13, loaded.agility());
        assertEquals(14, loaded.intelligence());
        assertEquals(0, loaded.unspentAttributePoints());
        assertTrue(loaded.learnedSkills().isEmpty());
        assertTrue(loaded.weaponMastery().isEmpty());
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


    private static void createSymbolicLinkOrSkip(Path link, Path target) throws IOException {
        try {
            Files.createSymbolicLink(link, target);
        } catch (UnsupportedOperationException | SecurityException exception) {
            Assumptions.abort("Symbolic links are not supported by this test environment: "
                    + exception.getMessage());
        } catch (IOException exception) {
            Assumptions.abort("Could not create a symbolic link in this test environment: "
                    + exception.getMessage());
        }
    }

    @Test
    void rejectsSymbolicLinksForPrimaryAndBackupFiles() throws IOException {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile original = PlayerProfile.create(playerId, "Adventurer");
        storage.save(original);

        Path primary = directory.resolve(playerId + ".properties");
        Path backup = directory.resolve(playerId + ".properties.bak");
        Path external = directory.getParent().resolve("external-" + playerId + ".properties");
        Files.copy(primary, external);
        try {
            Files.delete(primary);
            Files.delete(backup);
            createSymbolicLinkOrSkip(primary, external);

            assertThrows(IOException.class, () -> storage.load(playerId, "Adventurer"));
            assertThrows(IOException.class, () -> storage.save(original.addExperience(10)));

            Files.delete(primary);
            createSymbolicLinkOrSkip(backup, external);

            assertThrows(IOException.class, () -> storage.load(playerId, "Adventurer"));
            assertThrows(IOException.class, () -> storage.save(original.addExperience(10)));
        } finally {
            Files.deleteIfExists(primary);
            Files.deleteIfExists(backup);
            Files.deleteIfExists(external);
        }
    }

    @Test
    void rejectsSymbolicLinkInParentDirectoryOfStorageDirectory() throws IOException {
        Path realParent = directory.resolve("real-parent");
        Files.createDirectories(realParent.resolve("players"));
        Path linkedParent = directory.resolve("linked-parent");
        createSymbolicLinkOrSkip(linkedParent, realParent);

        ProfileStorage storage = new ProfileStorage(linkedParent.resolve("players"));
        UUID playerId = UUID.randomUUID();

        assertThrows(IOException.class, () -> storage.load(playerId, "Adventurer"));
        assertThrows(IOException.class,
                () -> storage.save(PlayerProfile.create(playerId, "Adventurer")));
    }

    @Test
    void rejectsSymbolicLinkStorageDirectory() throws IOException {
        Path realDirectory = directory.resolve("real");
        Files.createDirectories(realDirectory);
        Path linkedDirectory = directory.resolve("linked");
        createSymbolicLinkOrSkip(linkedDirectory, realDirectory);

        ProfileStorage storage = new ProfileStorage(linkedDirectory);
        UUID playerId = UUID.randomUUID();

        assertThrows(IOException.class, () -> storage.load(playerId, "Adventurer"));
        assertThrows(IOException.class,
                () -> storage.save(PlayerProfile.create(playerId, "Adventurer")));
    }
}
