package net.therian.core.command;

import org.bukkit.entity.Player;

/** Prevents delayed command responses from targeting a player who has rejoined. */
final class CommandCallbackGuard {
    private CommandCallbackGuard() {
    }

    static boolean isCurrentSession(Player expectedPlayer, Player onlinePlayer) {
        return expectedPlayer != null && expectedPlayer == onlinePlayer;
    }
}
