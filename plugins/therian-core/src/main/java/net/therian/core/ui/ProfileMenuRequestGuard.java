package net.therian.core.ui;

/** Rejects asynchronous GUI callbacks from an old player session or replaced inventory view. */
final class ProfileMenuRequestGuard {
    private ProfileMenuRequestGuard() {
    }

    static boolean isCurrentSession(Object requestedPlayer, Object onlinePlayer) {
        return requestedPlayer != null && requestedPlayer == onlinePlayer;
    }

    static boolean isSameSessionAndView(
            Object requestedPlayer,
            Object onlinePlayer,
            Object requestedInventory,
            Object currentInventory) {
        return isCurrentSession(requestedPlayer, onlinePlayer)
                && requestedInventory != null
                && requestedInventory == currentInventory;
    }
}
