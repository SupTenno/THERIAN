package net.therian.core.command;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class CommandCallbackGuardTest {
    @Test
    void acceptsOnlyTheOriginalPlayerSession() {
        Object original = new Object();
        Object rejoined = new Object();

        assertTrue(CommandCallbackGuard.isCurrentSession(original, original));
        assertFalse(CommandCallbackGuard.isCurrentSession(original, rejoined));
        assertFalse(CommandCallbackGuard.isCurrentSession(original, null));
        assertFalse(CommandCallbackGuard.isCurrentSession(null, original));
    }
}
