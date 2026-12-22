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
        Set<String> learnedSkills,
        Map<String, Integer> weaponMastery
) {
    public static final int MAX_LEVEL = 100;

    /** Backwards-compatible constructor for profiles created before skill progression. */
    public PlayerProfile(UUID playerId, String playerName, int level, long experience,
                         int strength, int vitality, int agility, int intelligence) {
        this(playerId, playerName, level, experience, strength, vitality, agility, intelligence,
                Set.of(), Map.of());
    }

    public PlayerProfile {
        if (playerId == null) throw new IllegalArgumentException("playerId cannot be null");
        if (playerName == null || playerName.isBlank()) throw new IllegalArgumentException("playerName cannot be blank");
        if (level < 1 || level > MAX_LEVEL) throw new IllegalArgumentException("level must be between 1 and " + MAX_LEVEL);
        if (experience < 0) throw new IllegalArgumentException("experience cannot be negative");
        if (level == MAX_LEVEL && experience != 0) throw new IllegalArgumentException("experience must be zero at maximum level");
        if (level < MAX_LEVEL && experience >= experienceToNextLevel(level))
            throw new IllegalArgumentException("experience exceeds the current level threshold");
        if (strength < 0 || vitality < 0 || agility < 0 || intelligence < 0)
            throw new IllegalArgumentException("stats cannot be negative");

        learnedSkills = Set.copyOf(learnedSkills);
        weaponMastery = Map.copyOf(weaponMastery);
        for (String skillId : learnedSkills) {
            if (skillId == null || !isNamespacedId(skillId))
                throw new IllegalArgumentException("Invalid learned skill ID: " + skillId);
        }
        for (var entry : weaponMastery.entrySet()) {
            if (entry.getKey() == null || !isNamespacedId(entry.getKey())
                    || entry.getValue() == null || entry.getValue() < 0 || entry.getValue() > 100)
                throw new IllegalArgumentException("Invalid weapon mastery entry");
        }
    }

    public static PlayerProfile create(UUID playerId, String playerName) {
        return new PlayerProfile(playerId, playerName, 1, 0, 5, 5, 5, 5, Set.of(), Map.of());
    }

    public PlayerProfile withName(String name) {
        return copy(name, level, experience, strength, vitality, agility, intelligence, learnedSkills, weaponMastery);
    }

    public PlayerProfile learnSkill(String skillId) {
        if (skillId == null || !isNamespacedId(skillId)) throw new IllegalArgumentException("Invalid skill ID");
        if (learnedSkills.contains(skillId)) throw new IllegalStateException("Skill already learned: " + skillId);
        Set<String> updated = new HashSet<>(learnedSkills);
        updated.add(skillId);
        return copy(playerName, level, experience, strength, vitality, agility, intelligence, updated, weaponMastery);
    }

    public PlayerProfile addWeaponMastery(String weaponId, int amount) {
        if (weaponId == null || !isNamespacedId(weaponId) || amount < 0) {
            throw new IllegalArgumentException("Invalid weapon mastery update");
        }
        return addWeaponMastery(Map.of(weaponId, amount));
    }

    /** Applies several weapon mastery gains in one immutable profile update. */
    public PlayerProfile addWeaponMastery(Map<String, Integer> gains) {
        if (gains == null) throw new IllegalArgumentException("Weapon mastery gains cannot be null");
        Map<String, Integer> updated = new HashMap<>(weaponMastery);
        for (var entry : gains.entrySet()) {
            String weaponId = entry.getKey();
            Integer amount = entry.getValue();
            if (weaponId == null || !isNamespacedId(weaponId) || amount == null || amount < 0) {
                throw new IllegalArgumentException("Invalid weapon mastery update");
            }
            if (amount == 0) continue;
            updated.put(weaponId, (int) Math.min(100L,
                    (long) updated.getOrDefault(weaponId, 0) + amount));
        }
        if (updated.equals(weaponMastery)) return this;
        return copy(playerName, level, experience, strength, vitality, agility, intelligence, learnedSkills, updated);
    }

    public PlayerProfile addExperience(long amount) {
        if (amount < 0) throw new IllegalArgumentException("experience amount cannot be negative");
        if (amount == 0 || level == MAX_LEVEL) return this;

        long remaining = Math.addExact(experience, amount);
        int nextLevel = level;
        while (nextLevel < MAX_LEVEL) {
            long required = experienceToNextLevel(nextLevel);
            if (remaining < required) break;
            remaining -= required;
            nextLevel++;
        }
        if (nextLevel == MAX_LEVEL) remaining = 0;
        return copy(playerName, nextLevel, remaining, strength, vitality, agility, intelligence, learnedSkills, weaponMastery);
    }

    public static long experienceToNextLevel(int currentLevel) {
        if (currentLevel < 1 || currentLevel >= MAX_LEVEL)
            throw new IllegalArgumentException("currentLevel must be between 1 and " + (MAX_LEVEL - 1));
        return 100L + (long) (currentLevel - 1) * 50L;
    }

    public long experienceRequiredForNextLevel() {
        return level == MAX_LEVEL ? 0 : experienceToNextLevel(level);
    }

    private PlayerProfile copy(String name, int newLevel, long newExperience,
                               int str, int vit, int agi, int intel,
                               Set<String> skills, Map<String, Integer> mastery) {
        return new PlayerProfile(playerId, name, newLevel, newExperience,
                str, vit, agi, intel, skills, mastery);
    }

    private static boolean isNamespacedId(String value) {
        return value.matches("[a-z0-9_.-]+:[a-z0-9_./-]+");
    }
}