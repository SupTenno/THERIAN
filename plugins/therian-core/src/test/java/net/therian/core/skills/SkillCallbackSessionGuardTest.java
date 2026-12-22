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
    void rejectsMissingSessions() {
        Object session = new Object();

        assertFalse(SkillCallbackSessionGuard.isCurrentSession(null, session));
        assertFalse(SkillCallbackSessionGuard.isCurrentSession(session, null));
        assertFalse(SkillCallbackSessionGuard.isCurrentSession(null, null));
    }
}
