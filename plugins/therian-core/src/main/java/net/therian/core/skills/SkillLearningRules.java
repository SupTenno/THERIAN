package net.therian.core.skills;

import net.therian.core.profile.PlayerProfile;
import java.util.Set;

/** Pure domain rules; contains no Bukkit/Paper types. */
public final class SkillLearningRules {
    private SkillLearningRules() {}

    public static boolean meetsRequirements(PlayerProfile profile, SkillDefinition skill, Set<String> learned) {
        if (profile == null || skill == null || learned == null || learned.contains(skill.id())) return false;
        return profile.level() >= skill.requiredLevel()
                && profile.agility() >= skill.requiredAgility()
                && profile.strength() >= skill.requiredStrength()
                && profile.intelligence() >= skill.requiredIntelligence()
                && learned.containsAll(skill.prerequisites());
    }

    public static boolean canLearnFromMentor(PlayerProfile profile, SkillDefinition skill,
                                              TrainingDiscipline mentor, Set<String> learned) {
        return mentor != null && skill != null && skill.source() == SkillSource.GUILD
                && skill.discipline() == mentor && meetsRequirements(profile, skill, learned);
    }

    public static boolean canLearnFromScroll(PlayerProfile profile, SkillDefinition skill,
                                              boolean ownsScroll, Set<String> learned) {
        return skill != null && skill.source() == SkillSource.SCROLL && ownsScroll
                && meetsRequirements(profile, skill, learned);
    }
}
