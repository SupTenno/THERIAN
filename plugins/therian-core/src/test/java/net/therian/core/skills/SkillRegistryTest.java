package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;

class SkillRegistryTest {
    @Test
    void acceptsPrerequisitesThatWereRegisteredFirst() {
        SkillRegistry registry = new SkillRegistry();
        SkillDefinition advanced = new SkillDefinition(
                "therian:mage/advanced_bolt",
                TrainingDiscipline.MAGE,
                SkillSource.GUILD,
                8, 0, 0, 14,
                Set.of("therian:mage/arcane_bolt")
        );

        assertDoesNotThrow(() -> registry.register(advanced));
        assertSame(advanced, registry.get(advanced.id()));
    }

    @Test
    void rejectsUnknownPrerequisitesInsteadOfRegisteringUnlearnableSkill() {
        SkillRegistry registry = new SkillRegistry();
        SkillDefinition invalid = new SkillDefinition(
                "therian:mage:unbound_bolt",
                TrainingDiscipline.MAGE,
                SkillSource.GUILD,
                8, 0, 0, 14,
                Set.of("therian:mage/missing_skill")
        );

        IllegalArgumentException error = assertThrows(
                IllegalArgumentException.class,
                () -> registry.register(invalid)
        );

        assertTrue(error.getMessage().contains("therian:mage/missing_skill"));
        assertNull(registry.get(invalid.id()));
    }

    @Test
    void rejectsDuplicateSkillIds() {
        SkillRegistry registry = new SkillRegistry();
        SkillDefinition duplicate = new SkillDefinition(
                "therian:mage/arcane_bolt",
                TrainingDiscipline.MAGE,
                SkillSource.GUILD,
                10, 0, 0, 16,
                Set.of()
        );

        assertThrows(IllegalArgumentException.class, () -> registry.register(duplicate));
    }

    @Test
    void rejectsNullDefinitions() {
        SkillRegistry registry = new SkillRegistry();
        assertThrows(IllegalArgumentException.class, () -> registry.register(null));
    }
}
