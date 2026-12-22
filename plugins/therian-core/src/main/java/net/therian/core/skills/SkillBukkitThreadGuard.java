package net.therian.core.skills;

/** Fails fast when a public skill API is invoked outside the Paper server thread. */
final class SkillBukkitThreadGuard {
    private SkillBukkitThreadGuard() {
    }

    static void requirePrimaryThread(boolean primaryThread) {
        if (!primaryThread) {
            throw new IllegalStateException("THERIAN skill operations must run on the server thread");
        }
    }
}
