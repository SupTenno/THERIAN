package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;

class SkillRegistryTest {
    @Test
    void keepsDefaultCatalogueValid() {
        SkillRegistry registry = new SkillRegistry();

        assertEquals(5, registry.all().size());
        assertNotNull(registry.get("therian:warrior/power_strike"));
        assertNotNull(registry.get("therian:summoner/wolf_call"));
    }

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
    void acceptsPrerequisiteRegisteredInAnEarlierBatch() {
        SkillRegistry registry = new SkillRegistry();
        SkillDefinition basic = definition("therian:mage/basic_bolt", Set.of());
        SkillDefinition advanced = definition(
                "therian:mage/advanced_bolt", Set.of(basic.id()));

        registry.register(basic);
        registry.register(advanced);

        assertSame(advanced, registry.get(advanced.id()));
    }

    @Test
    void rejectsUnknownPrerequisitesWithoutRegisteringTheBatch() {
        SkillRegistry registry = new SkillRegistry();
        SkillDefinition valid = definition("therian:mage/valid_bolt", Set.of());
        SkillDefinition invalid = definition(
                "therian:mage/unbound_bolt", Set.of("therian:mage/missing_skill"));

        IllegalArgumentException error = assertThrows(
                IllegalArgumentException.class, () -> registry.registerAll(List.of(valid, invalid)));

        assertTrue(error.getMessage().contains("therian:mage/missing_skill"));
        assertNull(registry.get(valid.id()));
        assertNull(registry.get(invalid.id()));
    }

    @Test
    void rejectsCyclicPrerequisitesWithoutPartiallyRegisteringBatch() {
        SkillRegistry registry = new SkillRegistry();
        SkillDefinition first = definition("therian:mage/first", Set.of("therian:mage/second"));
        SkillDefinition second = definition("therian:mage/second", Set.of("therian:mage/first"));

        IllegalArgumentException error = assertThrows(
                IllegalArgumentException.class, () -> registry.registerAll(List.of(first, second)));

        assertTrue(error.getMessage().contains("therian:mage/first"));
        assertTrue(error.getMessage().contains("therian:mage/second"));
        assertNull(registry.get(first.id()));
        assertNull(registry.get(second.id()));
    }

    @Test
    void rejectsDuplicateSkillIdsWithoutChangingExistingDefinition() {
        SkillRegistry registry = new SkillRegistry();
        SkillDefinition original = registry.get("therian:mage/arcane_bolt");
        SkillDefinition duplicate = definition(original.id(), Set.of());

        assertThrows(IllegalArgumentException.class, () -> registry.register(duplicate));
        assertSame(original, registry.get(original.id()));
    }

    @Test
    void rejectsNullDefinitionsAndBatches() {
        SkillRegistry registry = new SkillRegistry();

        assertThrows(IllegalArgumentException.class, () -> registry.register(null));
        assertThrows(IllegalArgumentException.class, () -> registry.registerAll(null));
        assertThrows(IllegalArgumentException.class, () -> registry.registerAll(java.util.Arrays.asList(
                definition("therian:mage/valid", Set.of()), null)));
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
