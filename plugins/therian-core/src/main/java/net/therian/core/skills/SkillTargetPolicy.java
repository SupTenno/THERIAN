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

    public static TargetKind classify(boolean player, boolean npc, boolean protectedEntity,
                                      boolean tamed, boolean hostileMob) {
        if (player) return TargetKind.PLAYER;
        if (npc) return TargetKind.NPC;
        if (protectedEntity) return TargetKind.PROTECTED;
        if (tamed) return TargetKind.PET_OR_SUMMON;
        if (hostileMob) return TargetKind.HOSTILE_MOB;
        return TargetKind.NEUTRAL_MOB;
    }

    public static boolean canTarget(TargetKind kind) {
        return kind == TargetKind.HOSTILE_MOB;
    }
}
