package net.therian.core.profile;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import static org.junit.jupiter.api.Assertions.*;

class ProfileStorageTest {
    @TempDir Path directory;

    @Test void savesAndLoadsProfileIncludingSkillsAndMastery() throws IOException {
        UUID id = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        PlayerProfile original = PlayerProfile.create(id, "FirstName")
                .addExperience(135)
                .learn("therian:warrior/power_strike")
                .addWeaponMastery("therian:sword", 17);
        storage.save(original);
        PlayerProfile loaded = storage.load(id, "LatestName");
        assertEquals(id, loaded.playerId());
        assertEquals("LatestName", loaded.playerName());
        assertEquals(original.level(), loaded.level());
        assertEquals(original.experience(), loaded.experience());
        assertEquals(Set.of("therian:warrior/power_strike"), loaded.learnedSkills());
        assertEquals(Map.of("therian:sword", 17), loaded.weaponMastery());
    }

    @Test void missingProfileCreatesDefaults() throws IOException {
        UUID id = UUID.randomUUID();
        assertEquals(PlayerProfile.create(id, "NewPlayer"),
                new ProfileStorage(directory).load(id, "NewPlayer"));
    }

    @Test void migratesSchemaOneWithoutLosingBaseStats() throws IOException {
        UUID id = UUID.randomUUID();
        Files.createDirectories(directory);
        Files.writeString(directory.resolve(id + ".properties"),
                "schema=1\nuuid=" + id + "\nname=OldName\nlevel=4\nexperience=0\n"
                        + "strength=9\nvitality=8\nagility=7\nintelligence=6\n");
        PlayerProfile migrated = new ProfileStorage(directory).load(id, "NewName");
        assertEquals(4, migrated.level());
        assertEquals(9, migrated.strength());
        assertTrue(migrated.learnedSkills().isEmpty());
        assertTrue(migrated.weaponMastery().isEmpty());
    }

    @Test void rejectsUnsupportedSchema() throws IOException {
        UUID id = UUID.randomUUID();
        Files.createDirectories(directory);
        Files.writeString(directory.resolve(id + ".properties"), "schema=99\nuuid=" + id + "\n");
        assertThrows(IOException.class, () -> new ProfileStorage(directory).load(id, "Player"));
    }
}
