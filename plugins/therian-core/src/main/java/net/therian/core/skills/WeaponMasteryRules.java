package net.therian.core.skills;

import java.util.Map;

/** Weapon families are independent of training disciplines. */
public final class WeaponMasteryRules {
    private WeaponMasteryRules() {}

    public static double damageMultiplier(int mastery) {
        if (mastery < 0 || mastery > 100) throw new IllegalArgumentException("mastery must be 0..100");
        return 1.0 + mastery * 0.0025;
    }

    public static int masteryFromHit(int current, int amount) {
        if (current < 0 || current > 100 || amount < 0) throw new IllegalArgumentException("Invalid mastery");
        return (int) Math.min(100L, (long) current + amount);
    }

    /** Progress is earned only from a final, accepted hit and never beyond the cap. */
    public static boolean shouldAwardProgress(boolean cancelled, double finalDamage, int currentMastery) {
        if (currentMastery < 0 || currentMastery > 100) {
            throw new IllegalArgumentException("mastery must be 0..100");
        }
        return !cancelled && finalDamage > 0.0 && currentMastery < 100;
    }

    /** Returns null until the asynchronous profile snapshot has populated the mastery map. */
    static Integer masteryForLoadedProfile(Map<String, Integer> values, String familyId) {
        if (values == null) return null;
        if (familyId == null) throw new IllegalArgumentException("familyId cannot be null");
        return values.getOrDefault(familyId, 0);
    }
}
