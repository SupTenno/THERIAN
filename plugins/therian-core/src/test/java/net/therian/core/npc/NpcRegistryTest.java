package net.therian.core.npc;

import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

class NpcRegistryTest {
    @Test
    void resolvesOnlyStableIdsAndReturnsImmutableSnapshot() {
        NpcDefinition elder = new NpcDefinition(
                "therian:npc/elder", "Староста", List.of("Добро пожаловать."));
        NpcRegistry registry = new NpcRegistry(List.of(elder));

        assertSame(elder, registry.get("therian:npc/elder"));
        assertNull(registry.get("elder"));
        assertThrows(UnsupportedOperationException.class, () -> registry.all().clear());
    }

    @Test
    void rejectsDuplicateIds() {
        NpcDefinition first = new NpcDefinition(
                "therian:npc/elder", "Староста", List.of("Первый текст."));
        NpcDefinition second = new NpcDefinition(
                "therian:npc/elder", "Другой староста", List.of("Другой текст."));

        assertThrows(IllegalArgumentException.class, () -> new NpcRegistry(List.of(first, second)));
    }
}
