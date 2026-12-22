package net.therian.core.npc;

import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

class NpcDefinitionTest {
    @Test
    void acceptsNamespacedIdAndCopiesDialogue() {
        var source = new java.util.ArrayList<>(List.of("Добро пожаловать."));
        NpcDefinition definition = new NpcDefinition("therian:npc/elder", "Староста", source);
        source.add("Эта строка не должна попасть в определение.");

        assertEquals(List.of("Добро пожаловать."), definition.dialogue());
        assertThrows(UnsupportedOperationException.class,
                () -> definition.dialogue().add("Изменение запрещено."));
    }

    @Test
    void rejectsInvalidIdsNamesAndDialogue() {
        assertThrows(IllegalArgumentException.class,
                () -> new NpcDefinition("Elder", "Староста", List.of("Привет.")));
        assertThrows(IllegalArgumentException.class,
                () -> new NpcDefinition("therian:npc/elder", " ", List.of("Привет.")));
        assertThrows(IllegalArgumentException.class,
                () -> new NpcDefinition("therian:npc/elder", "Староста", List.of()));
        assertThrows(IllegalArgumentException.class,
                () -> new NpcDefinition("therian:npc/elder", "Староста",
                        java.util.Collections.singletonList(null)));
        assertThrows(IllegalArgumentException.class,
                () -> new NpcDefinition("therian:npc/elder", "Староста",
                        List.of("x".repeat(257))));
    }
}
