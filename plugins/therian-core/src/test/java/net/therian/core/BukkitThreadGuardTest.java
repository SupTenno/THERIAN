package net.therian.core;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class BukkitThreadGuardTest {
    @Test
    void acceptsPrimaryThreadCalls() {
        assertDoesNotThrow(() -> BukkitThreadGuard.requirePrimaryThread(true, "test operation"));
    }

    @Test
    void rejectsAsyncCallsWithOperationInMessage() {
        IllegalStateException exception = assertThrows(
                IllegalStateException.class,
                () -> BukkitThreadGuard.requirePrimaryThread(false, "ProfileMenuService.open"));
        assertEquals(
                "ProfileMenuService.open must be called on the Paper server thread",
                exception.getMessage());
    }

    @Test
    void rejectsBlankOperationNames() {
        assertThrows(IllegalArgumentException.class,
                () -> BukkitThreadGuard.requirePrimaryThread(" "));
    }
}
