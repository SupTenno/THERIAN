package net.therian.core.profile;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class ProfileSkillPersistenceTest {
    @TempDir
    Path directory;

    @Test
    void schemaOneProfileMigratesToCurrentSchemaWithoutLosingBaseStats() throws IOException {
        UUID id = UUID.randomUUID();
        Files.writeString(directory.resolve(id + ".properties"),
                "schema=1\n"
                        + "uuid=" + id + "\n"
                        + "name=OldName\n"
                        + "level=4\n"
                        + "experience=25\n"
                        + "strength=9\n"
                        + "vitality=8\n"
                        + "agility=7\n"
                        + "intelligence=6\n");

        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile migrated = storage.load(id, "CurrentName");
        assertEquals(4, migrated.level());
        assertEquals(25, migrated.experience());
        assertEquals(9, migrated.strength());
        assertEquals(8, migrated.vitality());
        assertEquals(7, migrated.agility());
        assertEquals(6, migrated.intelligence());
        assertEquals(0, migrated.unspentAttributePoints());
        assertTrue(migrated.learnedSkills().isEmpty());
        assertTrue(migrated.weaponMastery().isEmpty());

        storage.save(migrated);
        String persisted = Files.readString(directory.resolve(id + ".properties"));
        assertTrue(persisted.contains("schema=3"));
        assertTrue(persisted.contains("skills="));
        assertTrue(persisted.contains("weapon_mastery="));
        assertTrue(persisted.contains("unspent_attribute_points=0"));
    }

    @Test
    void persistsSkillsAndWeaponMasteryAndRestoresBackup() throws IOException {
        UUID id = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile initial = PlayerProfile.create(id, "Adventurer")
                .learnSkill("therian:mage/arcane_bolt")
                .addWeaponMastery("therian:staff", 35);
        storage.save(initial);
        storage.save(initial.addExperience(10));

        PlayerProfile loaded = storage.load(id, "Adventurer");
        assertEquals(initial.learnedSkills(), loaded.learnedSkills());
        assertEquals(initial.weaponMastery(), loaded.weaponMastery());

        Path primary = directory.resolve(id + ".properties");
        Files.writeString(primary, "corrupt");
        PlayerProfile recovered = storage.load(id, "Adventurer");
        assertEquals(initial, recovered);
    }

    @Test
    void rejectsMalformedTrailingEntriesInSkillAndMasteryCollections() throws IOException {
        UUID id = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile profile = PlayerProfile.create(id, "Adventurer")
                .learnSkill("therian:mage/arcane_bolt")
                .addWeaponMastery("therian:staff", 10);
        storage.save(profile);
        Path primary = directory.resolve(id + ".properties");

        java.util.Properties properties = new java.util.Properties();
        try (var input = Files.newInputStream(primary)) {
            properties.load(input);
        }
        properties.setProperty("skills", "therian:mage/arcane_bolt,");
        try (var output = Files.newOutputStream(primary)) {
            properties.store(output, "malformed test profile");
        }
        assertThrows(IOException.class, () -> storage.load(id, "Adventurer"));

        properties.setProperty("skills", "therian:mage/arcane_bolt");
        properties.setProperty("weapon_mastery", "therian:staff=10,");
        try (var output = Files.newOutputStream(primary)) {
            properties.store(output, "malformed test profile");
        }
        assertThrows(IOException.class, () -> storage.load(id, "Adventurer"));
    }

    @Test
    void ignoresStaleDeterministicPrimaryTemporaryPath() throws IOException {
        UUID id = UUID.randomUUID();
        Path staleTemporary = directory.resolve(id + ".properties.tmp");
        Files.createDirectory(staleTemporary);
        Files.writeString(staleTemporary.resolve("marker"), "keep this directory");
        PlayerProfile profile = PlayerProfile.create(id, "Adventurer")
                .learnSkill("therian:mage/arcane_bolt");

        new ProfileStorage(directory).save(profile);

        assertEquals(profile, new ProfileStorage(directory).load(id, "Adventurer"));
        assertEquals("keep this directory", Files.readString(staleTemporary.resolve("marker")));
    }

    @Test
    void refusesUnsupportedFutureSchema() throws IOException {
        UUID id = UUID.randomUUID();
        Files.writeString(directory.resolve(id + ".properties"),
                "schema=99\nuuid=" + id + "\n");
        assertThrows(IOException.class, () -> new ProfileStorage(directory).load(id, "Adventurer"));
    }
}
