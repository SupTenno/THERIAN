package net.therian.core.profile;

import java.io.IOException;
import java.util.UUID;

/**
 * Persistence boundary for player profiles. Implementations must not access
 * Bukkit/Paper APIs and are called from the profile storage executor.
 */
public interface ProfileRepository {
    PlayerProfile load(UUID playerId, String playerName) throws IOException;

    void save(PlayerProfile profile) throws IOException;
}
