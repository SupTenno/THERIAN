package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;

class SkillRegistryTest {
    @Test
    void acceptsForwardDeclaredPrerequisitesWhenCatalogueIsComplete() {
        SkillRegistry registry = new SkillRegistry();
        registry.register(skill("therian:test/advanced", Set.of("therian:test/basic")));
        registry.register(skill("therian:test/basic", Set.of()));

        assertDoesNotThrow(registry::validate);
    }

    @Test
    void rejectsMissingPrerequisite() {
        SkillRegistry registry = new SkillRegistry();
        registry.register(skill("therian:test/advanced", Set.of("therian:test/missing")));

        IllegalArgumentException error = assertThrows(
                IllegalArgumentException.class, registry::validate);

        assertTrue(error.getMessage().contains("therian:test/missing"));
    }

    @Test
    void rejectsPrerequisiteCycles() {
        SkillRegistry registry = new SkillRegistry();
        registry.register(skill("therian:test/first", Set.of("therian:test/second")));
        registry.register(skill("therian:test/second", Set.of("therian:test/first")));

        IllegalArgumentException error = assertThrows(
                IllegalArgumentException.class, registry::validate);

        assertTrue(error.getMessage().contains("cycle"));
    }

    private static SkillDefinition skill(String id, Set<String> prerequisites) {
        return new SkillDefinition(id, TrainingDiscipline.WARRIOR, SkillSource.GUILD,
                1, 0, 0, 0, prerequisites);
    }
}
