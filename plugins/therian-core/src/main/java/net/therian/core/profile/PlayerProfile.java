package net.therian.core.profile;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/** Immutable RPG profile persisted independently from Bukkit player objects. */
public record PlayerProfile(
        UUID playerId,
        String playerName,
        int level,
        long experience,
        int strength,
        int vitality,
        int agility,
        int intelligence,
        int unspentAttributePoints,
        Set<String> learnedSkills,
        Map<String, Integer> weaponMastery
) {
    public static final int MAX_LEVEL = 100;

    /** Compatibility constructor for schema-v2 profile model callers. */
    public PlayerProfile(UUID playerId, String playerName, int level, long experience,
                         int strength, int vitality, int agility, int intelligence,
                         Set<String> learnedSkills, Map<String, Integer> weaponMastery) {
        this(playerId, playerName, level, experience, strength, vitality, agility, intelligence,
                0, learnedSkills, weaponMastery);
    }

    /** Compatibility constructor for profiles created before skill progression. */
    public PlayerProfile(UUID playerId, String playerName, int level, long experience,
                         int strength, int vitality, int agility, int intelligence) {
        this(playerId, playerName, level, experience, strength, vitality, agility, intelligence,
                0, Set.of(), Map.of());
    }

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
            throw new IllegalArgumentException("experience must be zero at maximum level");
        }
        if (level < MAX_LEVEL && experience >= experienceToNextLevel(level)) {
            throw new IllegalArgumentException("experience exceeds the current level threshold");
        }
        if (strength < 0 || vitality < 0 || agility < 0 || intelligence < 0) {
            throw new IllegalArgumentException("stats cannot be negative");
        }
        if (unspentAttributePoints < 0) {
            throw new IllegalArgumentException("unspentAttributePoints cannot be negative");
        }

        learnedSkills = Set.copyOf(learnedSkills);
        weaponMastery = Map.copyOf(weaponMastery);
        for (String skillId : learnedSkills) {
            if (skillId == null || !isNamespacedId(skillId)) {
                throw new IllegalArgumentException("Invalid learned skill ID: " + skillId);
            }
        }
        for (var entry : weaponMastery.entrySet()) {
            if (entry.getKey() == null || !isNamespacedId(entry.getKey())
                    || entry.getValue() == null || entry.getValue() < 0 || entry.getValue() > 100) {
                throw new IllegalArgumentException("Invalid weapon mastery entry");
            }
        }
    }

    public static PlayerProfile create(UUID playerId, String playerName) {
        return new PlayerProfile(playerId, playerName, 1, 0, 5, 5, 5, 5, 0, Set.of(), Map.of());
    }

    public PlayerProfile withName(String name) {
        return copy(name, level, experience, strength, vitality, agility, intelligence,
                unspentAttributePoints, learnedSkills, weaponMastery);
    }

    public PlayerProfile grantAttributePoints(int amount) {
        if (amount <= 0) {
            throw new IllegalArgumentException("Attribute point amount must be positive");
        }
        return copy(playerName, level, experience, strength, vitality, agility, intelligence,
                Math.addExact(unspentAttributePoints, amount), learnedSkills, weaponMastery);
    }

    public PlayerProfile allocateAttributePoint(CharacterAttribute attribute) {
        if (attribute == null) {
            throw new IllegalArgumentException("attribute cannot be null");
        }
        if (unspentAttributePoints == 0) {
            throw new InsufficientAttributePointsException();
        }

        int updatedStrength = strength;
        int updatedVitality = vitality;
        int updatedAgility = agility;
        int updatedIntelligence = intelligence;
        switch (attribute) {
            case STRENGTH -> updatedStrength = Math.addExact(updatedStrength, 1);
            case VITALITY -> updatedVitality = Math.addExact(updatedVitality, 1);
            case AGILITY -> updatedAgility = Math.addExact(updatedAgility, 1);
            case INTELLIGENCE -> updatedIntelligence = Math.addExact(updatedIntelligence, 1);
        }

        return copy(playerName, level, experience, updatedStrength, updatedVitality,
                updatedAgility, updatedIntelligence, unspentAttributePoints - 1,
                learnedSkills, weaponMastery);
    }

    public PlayerProfile learnSkill(String skillId) {
        if (skillId == null || !isNamespacedId(skillId)) {
            throw new IllegalArgumentException("Invalid skill ID");
        }
        if (learnedSkills.contains(skillId)) {
            throw new IllegalStateException("Skill already learned: " + skillId);
        }
        Set<String> updated = new HashSet<>(learnedSkills);
        updated.add(skillId);
        return copy(playerName, level, experience, strength, vitality, agility, intelligence,
                unspentAttributePoints, updated, weaponMastery);
    }

    public PlayerProfile addWeaponMastery(String weaponId, int amount) {
        if (weaponId == null || !isNamespacedId(weaponId) || amount < 0) {
            throw new IllegalArgumentException("Invalid weapon mastery update");
        }
        int current = weaponMastery.getOrDefault(weaponId, 0);
        if (amount == 0 || current == 100) {
            return this;
        }
        int next = (int) Math.min(100L, (long) current + amount);
        if (next == current) {
            return this;
        }
        Map<String, Integer> updated = new HashMap<>(weaponMastery);
        updated.put(weaponId, next);
        return copy(playerName, level, experience, strength, vitality, agility, intelligence,
                unspentAttributePoints, learnedSkills, updated);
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
        return copy(playerName, nextLevel, remaining, strength, vitality, agility, intelligence,
                unspentAttributePoints, learnedSkills, weaponMastery);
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

    private PlayerProfile copy(String name, int newLevel, long newExperience,
                               int newStrength, int newVitality, int newAgility, int newIntelligence,
                               int points, Set<String> skills, Map<String, Integer> mastery) {
        return new PlayerProfile(playerId, name, newLevel, newExperience,
                newStrength, newVitality, newAgility, newIntelligence, points, skills, mastery);
    }

    private static boolean isNamespacedId(String value) {
        return value.matches("[a-z0-9_.-]+:[a-z0-9_./-]+");
    }
}
