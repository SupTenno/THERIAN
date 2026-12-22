package net.therian.core.skills;

/** Identity guard for asynchronous skill callbacks targeting a player session. */
final class SkillCallbackSessionGuard {
    private SkillCallbackSessionGuard() {
    }

    static boolean isCurrentSession(Object expectedSession, Object currentSession) {
        return expectedSession != null && expectedSession == currentSession;
    }
}
