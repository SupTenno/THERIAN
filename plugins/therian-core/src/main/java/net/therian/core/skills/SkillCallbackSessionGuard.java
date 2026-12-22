package net.therian.core.skills;

/** Identity guard for asynchronous skill callbacks targeting a player session. */
final class SkillCallbackSessionGuard {
    private SkillCallbackSessionGuard() {
    }

    static boolean isCurrentSession(Object expectedSession, Object currentSession) {
        return expectedSession != null && expectedSession == currentSession;
    }

    static boolean isCurrentSessionAndView(
            Object expectedSession, Object currentSession, Object expectedView, Object currentView) {
        return isCurrentSession(expectedSession, currentSession)
                && expectedView != null && expectedView == currentView;
    }
}
