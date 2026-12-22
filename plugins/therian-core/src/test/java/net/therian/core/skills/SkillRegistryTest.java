package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;

class SkillRegistryTest {
    @Test
    void acceptsForwardReferencesWithinOneRegistrationBatch() {
        SkillRegistry registry = new SkillRegistry();
        SkillDefinition advanced = definition(
                "therian:mage/advanced_bolt", Set.of("therian:mage/basic_bolt"));
        SkillDefinition basic = definition("therian:mage/basic_bolt", Set.of());

        assertDoesNotThrow(() -> registry.registerAll(List.of(advanced, basic)));
        assertSame(advanced, registry.get(advanced.id()));
        assertSame(basic, registry.get(basic.id()));
    }

    @Test
    void rejectsUnknownPrerequisitesWithoutRegisteringTheSkill() {
        SkillRegistry registry = new SkillRegistry();
        SkillDefinition invalid = definition(
                "therian:mage/unbound_bolt", Set.of("therian:mage/missing_skill"));

        IllegalArgumentException error = assertThrows(
                IllegalArgumentException.class, () -> registry.register(invalid));

        assertTrue(error.getMessage().contains("therian:mage/missing_skill"));
        assertNull(registry.get(invalid.id()));
    }

    @Test
    void rejectsCyclicPrerequisitesWithoutPartiallyRegisteringBatch() {
        SkillRegistry registry = new SkillRegistry();
        SkillDefinition first = definition("therian:mage/first", Set.of("therian:mage/second"));
        SkillDefinition second = definition("therian:mage/second", Set.of("therian:mage/first"));

        assertThrows(IllegalArgumentException.class,
                () -> registry.registerAll(List.of(first, second)));

        assertNull(registry.get(first.id()));
        assertNull(registry.get(second.id()));
    }

    @Test
    void rejectsDuplicateSkillIds() {
        SkillRegistry registry = new SkillRegistry();
        SkillDefinition duplicate = definition("therian:mage/arcane_bolt", Set.of());

        assertThrows(IllegalArgumentException.class, () -> registry.register(duplicate));
    }

    @Test
    void rejectsNullDefinitionsAndBatches() {
        SkillRegistry registry = new SkillRegistry();

        assertThrows(IllegalArgumentException.class, () -> registry.register(null));
        assertThrows(IllegalArgumentException.class, () -> registry.registerAll(null));
    }


    @Test
    void validatesDeepPrerequisiteChainsWithoutRecursiveStackGrowth() {
        SkillRegistry registry = new SkillRegistry();
        List<SkillDefinition> chain = new ArrayList<>();
        String previousId = null;
        for (int index = 0; index < 20_000; index++) {
            String id = "therian:test/skill_" + index;
            Set<String> prerequisites = previousId == null ? Set.of() : Set.of(previousId);
            chain.add(definition(id, prerequisites));
            previousId = id;
        }

        assertDoesNotThrow(() -> registry.registerAll(chain));
        assertSame(chain.get(chain.size() - 1), registry.get(previousId));
    }

    private static SkillDefinition definition(String id, Set<String> prerequisites) {
        return new SkillDefinition(
                id, TrainingDiscipline.MAGE, SkillSource.GUILD,
                8, 0, 0, 14, prerequisites
        );
    }
}
