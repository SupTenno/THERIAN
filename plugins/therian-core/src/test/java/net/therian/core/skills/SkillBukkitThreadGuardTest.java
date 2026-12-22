package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class SkillBukkitThreadGuardTest {
    @Test
    void acceptsPrimaryThreadCalls() {
        assertDoesNotThrow(() -> SkillBukkitThreadGuard.requirePrimaryThread(true));
    }

    @Test
    void rejectsAsynchronousCallsWithClearError() {
        IllegalStateException exception = assertThrows(
                IllegalStateException.class,
                () -> SkillBukkitThreadGuard.requirePrimaryThread(false));
        assertEquals("THERIAN skill operations must run on the server thread", exception.getMessage());
    }
}
