package net.therian.core.profile;

import java.util.Map;
import java.util.Set;
import java.util.UUID;

/** Immutable player data. Domain state contains no Bukkit objects. */
public record PlayerProfile(
        UUID playerId, String playerName, int level, long experience,
        int strength, int vitality, int agility, int intelligence,
        Set<String> learnedSkills, Map<String, Integer> weaponMastery
) {
    public static final int MAX_LEVEL = 100;

    /** Backwards-compatible constructor for schema-v1 callers and tests. */
    public PlayerProfile(UUID playerId, String playerName, int level, long experience,
                         int strength, int vitality, int agility, int intelligence) {
        this(playerId, playerName, level, experience, strength, vitality, agility, intelligence,
                Set.of(), Map.of());
    }

    public PlayerProfile {
        if (playerId == null) throw new IllegalArgumentException("playerId cannot be null");
        if (playerName == null || playerName.isBlank()) throw new IllegalArgumentException("playerName cannot be blank");
        if (level < 1 || level > MAX_LEVEL) throw new IllegalArgumentException("Invalid level");
        if (experience < 0 || (level == MAX_LEVEL && experience != 0)
                || (level < MAX_LEVEL && experience >= experienceToNextLevel(level)))
            throw new IllegalArgumentException("Invalid experience");
        if (strength < 0 || vitality < 0 || agility < 0 || intelligence < 0)
            throw new IllegalArgumentException("Stats cannot be negative");
        learnedSkills = Set.copyOf(learnedSkills);
        weaponMastery = Map.copyOf(weaponMastery);
        for (String id : learnedSkills) {
            if (id == null || !id.matches("[a-z0-9_.-]+:[a-z0-9_./-]+"))
                throw new IllegalArgumentException("Invalid learned skill ID: " + id);
        }
        for (var entry : weaponMastery.entrySet()) {
            if (entry.getKey() == null || !entry.getKey().matches("[a-z0-9_.-]+:[a-z0-9_./-]+")
                    || entry.getValue() == null || entry.getValue() < 0 || entry.getValue() > 100)
                throw new IllegalArgumentException("Invalid weapon mastery entry");
        }
    }

    public static PlayerProfile create(UUID id, String name) {
        return new PlayerProfile(id, name, 1, 0, 5, 5, 5, 5, Set.of(), Map.of());
    }

    public PlayerProfile withName(String name) {
        return copy(name, level, experience, strength, vitality, agility, intelligence, learnedSkills, weaponMastery);
    }

    public PlayerProfile learn(String skillId) {
        if (learnedSkills.contains(skillId)) throw new IllegalStateException("Skill already learned");
        var skills = new java.util.HashSet<>(learnedSkills);
        skills.add(skillId);
        return copy(playerName, level, experience, strength, vitality, agility, intelligence, skills, weaponMastery);
    }

    public PlayerProfile addWeaponMastery(String weaponId, int amount) {
        if (weaponId == null || !weaponId.matches("[a-z0-9_.-]+:[a-z0-9_./-]+") || amount < 0)
            throw new IllegalArgumentException("Invalid mastery update");
        var mastery = new java.util.HashMap<>(weaponMastery);
        mastery.put(weaponId, Math.min(100, Math.addExact(mastery.getOrDefault(weaponId, 0), amount)));
        return copy(playerName, level, experience, strength, vitality, agility, intelligence, learnedSkills, mastery);
    }

    public PlayerProfile addExperience(long amount) {
        if (amount < 0) throw new IllegalArgumentException("experience amount cannot be negative");
        if (amount == 0 || level == MAX_LEVEL) return this;
        long remaining = Math.addExact(experience, amount);
        int next = level;
        while (next < MAX_LEVEL && remaining >= experienceToNextLevel(next)) {
            remaining -= experienceToNextLevel(next++);
        }
        if (next == MAX_LEVEL) remaining = 0;
        return copy(playerName, next, remaining, strength, vitality, agility, intelligence, learnedSkills, weaponMastery);
    }

    public static long experienceToNextLevel(int currentLevel) {
        if (currentLevel < 1 || currentLevel >= MAX_LEVEL) throw new IllegalArgumentException("Invalid level");
        return 100L + (long) (currentLevel - 1) * 50L;
    }

    public long experienceRequiredForNextLevel() {
        return level == MAX_LEVEL ? 0 : experienceToNextLevel(level);
    }

    private PlayerProfile copy(String name, int lvl, long xp, int str, int vit, int agi, int intel,
                               Set<String> skills, Map<String, Integer> mastery) {
        return new PlayerProfile(playerId, name, lvl, xp, str, vit, agi, intel, skills, mastery);
    }
}
