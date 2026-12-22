package net.therian.core.command;

import org.bukkit.entity.Player;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class CommandCallbackGuardTest {
    @Test
    void acceptsOnlyTheOriginalPlayerSession() {
        Player original = org.mockito.Mockito.mock(Player.class);
        Player rejoined = org.mockito.Mockito.mock(Player.class);

        assertTrue(CommandCallbackGuard.isCurrentSession(original, original));
        assertFalse(CommandCallbackGuard.isCurrentSession(original, rejoined));
        assertFalse(CommandCallbackGuard.isCurrentSession(original, null));
        assertFalse(CommandCallbackGuard.isCurrentSession(null, original));
    }
}
