package net.therian.core.skills;

/** Pure decisions for the initial conservative combat target policy. */
public final class CombatTargetPolicy {
    public enum Category {
        HOSTILE_MOB,
        PLAYER,
        TAMEABLE,
        PASSIVE_OR_NEUTRAL,
        NON_LIVING,
        UNKNOWN
    }

    private CombatTargetPolicy() {}

    /** Until PvP and faction rules are approved, only hostile mobs are valid skill targets. */
    public static boolean canBeSkillTarget(Category category) {
        return category == Category.HOSTILE_MOB;
    }

    /** Weapon mastery is earned only from hostile mobs until an anti-farm policy is implemented. */
    public static boolean canGrantWeaponMastery(Category category) {
        return category == Category.HOSTILE_MOB;
    }
}
