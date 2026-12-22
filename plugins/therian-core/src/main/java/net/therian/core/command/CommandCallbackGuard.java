package net.therian.core.command;

/** Prevents delayed command responses from targeting a player who has rejoined. */
final class CommandCallbackGuard {
    private CommandCallbackGuard() {
    }

    static boolean isCurrentSession(Object expectedPlayer, Object onlinePlayer) {
        return expectedPlayer != null && expectedPlayer == onlinePlayer;
    }
}
