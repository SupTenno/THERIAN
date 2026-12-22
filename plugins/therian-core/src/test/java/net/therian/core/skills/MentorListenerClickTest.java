package net.therian.core.skills;

import org.bukkit.event.inventory.ClickType;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class MentorListenerClickTest {
    @Test
    void acceptsOnlyDirectLeftAndRightClicks() {
        assertTrue(MentorListener.isExplicitMentorClick(ClickType.LEFT));
        assertTrue(MentorListener.isExplicitMentorClick(ClickType.RIGHT));

        assertFalse(MentorListener.isExplicitMentorClick(ClickType.SHIFT_LEFT));
        assertFalse(MentorListener.isExplicitMentorClick(ClickType.SHIFT_RIGHT));
        assertFalse(MentorListener.isExplicitMentorClick(ClickType.DOUBLE_CLICK));
        assertFalse(MentorListener.isExplicitMentorClick(ClickType.NUMBER_KEY));
        assertFalse(MentorListener.isExplicitMentorClick(ClickType.SWAP_OFFHAND));
        assertFalse(MentorListener.isExplicitMentorClick(ClickType.DROP));
        assertFalse(MentorListener.isExplicitMentorClick(ClickType.CONTROL_DROP));
        assertFalse(MentorListener.isExplicitMentorClick(ClickType.MIDDLE));
        assertFalse(MentorListener.isExplicitMentorClick(ClickType.UNKNOWN));
    }
}
