package net.therian.core.ui;

import org.bukkit.event.inventory.ClickType;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ProfileMenuListenerTest {
    @Test
    void rejectsAsynchronousProfileMenuOperations() {
        IllegalStateException exception = org.junit.jupiter.api.Assertions.assertThrows(
                IllegalStateException.class,
                () -> ProfileMenuService.requirePrimaryThread(false));
        org.junit.jupiter.api.Assertions.assertEquals(
                "Profile menu operations must run on the server thread", exception.getMessage());
    }

    @Test
    void acceptsPrimaryThreadProfileMenuOperations() {
        org.junit.jupiter.api.Assertions.assertDoesNotThrow(
                () -> ProfileMenuService.requirePrimaryThread(true));
    }

    @Test
    void acceptsOnlyDirectLeftAndRightClicks() {
        assertTrue(ProfileMenuListener.isExplicitMenuClick(ClickType.LEFT));
        assertTrue(ProfileMenuListener.isExplicitMenuClick(ClickType.RIGHT));

        assertFalse(ProfileMenuListener.isExplicitMenuClick(ClickType.SHIFT_LEFT));
        assertFalse(ProfileMenuListener.isExplicitMenuClick(ClickType.SHIFT_RIGHT));
        assertFalse(ProfileMenuListener.isExplicitMenuClick(ClickType.DOUBLE_CLICK));
        assertFalse(ProfileMenuListener.isExplicitMenuClick(ClickType.NUMBER_KEY));
        assertFalse(ProfileMenuListener.isExplicitMenuClick(ClickType.SWAP_OFFHAND));
        assertFalse(ProfileMenuListener.isExplicitMenuClick(ClickType.DROP));
        assertFalse(ProfileMenuListener.isExplicitMenuClick(ClickType.CONTROL_DROP));
        assertFalse(ProfileMenuListener.isExplicitMenuClick(ClickType.MIDDLE));
        assertFalse(ProfileMenuListener.isExplicitMenuClick(ClickType.UNKNOWN));
    }
}
