package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class WeaponMasteryListenerStateTest {

    @Test
    void oldSessionFlushDoesNotForgetReconnectedPlayerName() {
        assertFalse(WeaponMasteryListener.shouldForgetPlayerName(true, false, false));
    }

    @Test
    void nameIsForgottenOnlyAfterSessionAndAllBatchesAreGone() {
        assertTrue(WeaponMasteryListener.shouldForgetPlayerName(false, false, false));
        assertFalse(WeaponMasteryListener.shouldForgetPlayerName(false, true, false));
        assertFalse(WeaponMasteryListener.shouldForgetPlayerName(false, false, true));
    }
}
