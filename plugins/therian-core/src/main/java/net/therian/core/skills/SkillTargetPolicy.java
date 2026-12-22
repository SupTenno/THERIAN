package net.therian.core.skills;

/**
 * Safe default policy for the current PvE skill prototype.
 * Only ordinary hostile mobs are valid targets until PvP, NPC and faction rules
 * are implemented as explicit gameplay systems.
 */
public final class SkillTargetPolicy {
    private SkillTargetPolicy() {}

    public enum TargetKind {
        HOSTILE_MOB,
        NEUTRAL_MOB,
        PLAYER,
        NPC,
        PET_OR_SUMMON,
        PROTECTED,
        UNKNOWN
    }

    public static boolean canTarget(TargetKind kind) {
        return kind == TargetKind.HOSTILE_MOB;
    }
}
