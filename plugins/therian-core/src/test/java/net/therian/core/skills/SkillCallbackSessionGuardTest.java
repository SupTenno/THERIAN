package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class SkillCallbackSessionGuardTest {
    @Test
    void acceptsTheOriginalSession() {
        Object session = new Object();

        assertTrue(SkillCallbackSessionGuard.isCurrentSession(session, session));
    }

    @Test
    void rejectsAReconnectedSessionWithTheSamePlayerIdentity() {
        Object originalSession = new Object();
        Object reconnectedSession = new Object();

        assertFalse(SkillCallbackSessionGuard.isCurrentSession(originalSession, reconnectedSession));
    }

    @Test
    void acceptsOnlyTheOriginalViewInTheOriginalSession() {
        Object session = new Object();
        Object view = new Object();
        Object replacementView = new Object();

        assertTrue(SkillCallbackSessionGuard.isCurrentSessionAndView(session, session, view, view));
        assertFalse(SkillCallbackSessionGuard.isCurrentSessionAndView(
                session, session, view, replacementView));
        assertFalse(SkillCallbackSessionGuard.isCurrentSessionAndView(
                session, new Object(), view, view));
    }

    @Test
    void rejectsMissingSessionsOrViews() {
        Object session = new Object();
        Object view = new Object();

        assertFalse(SkillCallbackSessionGuard.isCurrentSessionAndView(null, session, view, view));
        assertFalse(SkillCallbackSessionGuard.isCurrentSessionAndView(session, session, null, view));
        assertFalse(SkillCallbackSessionGuard.isCurrentSessionAndView(session, session, view, null));
    }

    @Test
    void rejectsMissingSessions() {
        Object session = new Object();

        assertFalse(SkillCallbackSessionGuard.isCurrentSession(null, session));
        assertFalse(SkillCallbackSessionGuard.isCurrentSession(session, null));
        assertFalse(SkillCallbackSessionGuard.isCurrentSession(null, null));
    }
}
