package net.therian.core.profile;

import net.therian.core.skills.SkillDefinition;
import net.therian.core.skills.SkillLearningRules;
import net.therian.core.skills.SkillSource;
import net.therian.core.skills.TrainingDiscipline;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Path;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.CompletionException;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.*;

class ProfileServiceSkillEligibilityTest {
    @TempDir
    Path directory;

    @Test
    void eligibilityIsCheckedAgainstLatestSerializedProfile() {
        UUID id = UUID.randomUUID();
        ProfileService service = new ProfileService(new ProfileStorage(directory));
        SkillDefinition skill = new SkillDefinition(
                "therian:warrior/test_strike", TrainingDiscipline.WARRIOR,
                SkillSource.GUILD, 3, 0, 0, 0, Set.of());

        try {
            PlayerProfile initial = service.load(id, "Adventurer").join();
            assertEquals(1, initial.level());

            service.addExperience(id, "Adventurer", 375).join();
            PlayerProfile learned = service.learnSkill(id, "Adventurer", skill.id(), current ->
                    SkillLearningRules.canLearnFromMentor(
                            current, skill, TrainingDiscipline.WARRIOR, current.learnedSkills())).join();

            assertEquals(3, learned.level());
            assertTrue(learned.learnedSkills().contains(skill.id()));
            assertEquals(ProfileState.READY, service.state(id));
        } finally {
            service.close();
        }
    }

    @Test
    void rejectedEligibilityDoesNotPersistOrPublishSkill() {
        UUID id = UUID.randomUUID();
        AtomicInteger saves = new AtomicInteger();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID playerId, String name) {
                return PlayerProfile.create(playerId, name);
            }

            @Override
            public void save(PlayerProfile profile) {
                saves.incrementAndGet();
            }
        };
        ProfileService service = new ProfileService(repository);

        try {
            service.load(id, "Adventurer").join();
            int savesBeforeLearning = saves.get();

            CompletionException failure = assertThrows(CompletionException.class,
                    () -> service.learnSkill(id, "Adventurer", "therian:mage/arcane_bolt", current -> false).join());

            assertInstanceOf(ProfileService.ProfileStorageException.class, failure.getCause());
            assertInstanceOf(ProfileService.SkillLearningRejectedException.class, failure.getCause().getCause());
            assertEquals(savesBeforeLearning, saves.get());
            assertFalse(service.snapshot(id, "Adventurer").join()
                    .learnedSkills().contains("therian:mage/arcane_bolt"));
            assertEquals(ProfileState.READY, service.state(id));
        } finally {
            service.close();
        }
    }

    @Test
    void concurrentLearningRequestsCannotCommitTheSameSkillTwice() {
        UUID id = UUID.randomUUID();
        ProfileService service = new ProfileService(new ProfileStorage(directory));

        try {
            service.load(id, "Adventurer").join();
            String skillId = "therian:mage/arcane_bolt";
            var first = service.learnSkill(id, "Adventurer", skillId, current -> true);
            var second = service.learnSkill(id, "Adventurer", skillId, current -> true);

            assertDoesNotThrow(first::join);
            assertThrows(CompletionException.class, second::join);
            assertEquals(1, service.snapshot(id, "Adventurer").join().learnedSkills().stream()
                    .filter(skillId::equals).count());
        } finally {
            service.close();
        }
    }
}
