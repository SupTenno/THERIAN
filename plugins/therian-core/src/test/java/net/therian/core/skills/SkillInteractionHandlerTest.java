package net.therian.core.skills;

import org.bukkit.event.EventHandler;
import org.bukkit.event.player.PlayerInteractEntityEvent;
import org.bukkit.event.player.PlayerInteractEvent;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

class SkillInteractionHandlerTest {
    @Test
    void mentorInteractionIgnoresAlreadyCancelledEvents() throws NoSuchMethodException {
        EventHandler handler = MentorListener.class
                .getMethod("onMentorInteract", PlayerInteractEntityEvent.class)
                .getAnnotation(EventHandler.class);

        assertNotNull(handler);
        assertTrue(handler.ignoreCancelled());
    }

    @Test
    void scrollUseIgnoresAlreadyCancelledEvents() throws NoSuchMethodException {
        EventHandler handler = SkillScrollListener.class
                .getMethod("onUse", PlayerInteractEvent.class)
                .getAnnotation(EventHandler.class);

        assertNotNull(handler);
        assertTrue(handler.ignoreCancelled());
    }
}
