package net.therian.core.profile;

import java.util.UUID;

/**
 * Immutable RPG profile persisted independently from Bukkit player objects.
 */
public record PlayerProfile(
        UUID playerId,
        String playerName,
        int level,
        long experience,
        int strength,
        int vitality,
        int agility,
        int intelligence
) {
    public static final int MAX_LEVEL = 100;

    public PlayerProfile {
        if (playerId == null) {
            throw new IllegalArgumentException("playerId cannot be null");
        }
        if (playerName == null || playerName.isBlank()) {
            throw new IllegalArgumentException("playerName cannot be blank");
        }
        if (level < 1 || level > MAX_LEVEL) {
            throw new IllegalArgumentException("level must be between 1 and " + MAX_LEVEL);
        }
        if (experience < 0) {
            throw new IllegalArgumentException("experience cannot be negative");
        }
        if (level == MAX_LEVEL && experience != 0) {
            throw new IllegalArgumentException("experience must be zero at the maximum level");
        }
        if (level < MAX_LEVEL && experience >= experienceToNextLevel(level)) {
            throw new IllegalArgumentException("experience exceeds the current level threshold");
        }
        if (strength < 0 || vitality < 0 || agility < 0 || intelligence < 0) {
            throw new IllegalArgumentException("stats cannot be negative");
        }
    }

    public static PlayerProfile create(UUID playerId, String playerName) {
        return new PlayerProfile(playerId, playerName, 1, 0, 5, 5, 5, 5);
    }

    public PlayerProfile withName(String name) {
        return new PlayerProfile(playerId, name, level, experience,
                strength, vitality, agility, intelligence);
    }

    public PlayerProfile addExperience(long amount) {
        if (amount < 0) {
            throw new IllegalArgumentException("experience amount cannot be negative");
        }
        if (amount == 0 || level == MAX_LEVEL) {
            return this;
        }

        long remaining = Math.addExact(experience, amount);
        int nextLevel = level;
        while (nextLevel < MAX_LEVEL) {
            long required = experienceToNextLevel(nextLevel);
            if (remaining < required) {
                break;
            }
            remaining -= required;
            nextLevel++;
        }
        if (nextLevel == MAX_LEVEL) {
            remaining = 0;
        }

        return new PlayerProfile(playerId, playerName, nextLevel, remaining,
                strength, vitality, agility, intelligence);
    }

    public static long experienceToNextLevel(int currentLevel) {
        if (currentLevel < 1 || currentLevel >= MAX_LEVEL) {
            throw new IllegalArgumentException("currentLevel must be between 1 and " + (MAX_LEVEL - 1));
        }
        return 100L + (long) (currentLevel - 1) * 50L;
    }

    public long experienceRequiredForNextLevel() {
        return level == MAX_LEVEL ? 0 : experienceToNextLevel(level);
    }
}
