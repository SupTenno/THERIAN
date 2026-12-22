package net.therian.core.skills;

import org.bukkit.GameMode;

import java.util.UUID;

/** Weapon families are independent of training disciplines. */
public final class WeaponMasteryRules {
    private WeaponMasteryRules() {}

    public static double damageMultiplier(int mastery) {
        if (mastery < 0 || mastery > 100) throw new IllegalArgumentException("mastery must be 0..100");
        return 1.0 + mastery * 0.0025;
    }

    public static double scaleDamage(double damage, int mastery) {
        if (!Double.isFinite(damage) || damage <= 0.0) {
            throw new IllegalArgumentException("damage must be finite and positive");
        }
        double scaled = damage * damageMultiplier(mastery);
        // Preserve the original valid damage rather than passing Infinity to Bukkit.
        return Double.isFinite(scaled) ? scaled : damage;
    }

    public static int masteryFromHit(int current, int amount) {
        if (current < 0 || current > 100 || amount < 0) throw new IllegalArgumentException("Invalid mastery");
        return (int) Math.min(100L, (long) current + amount);
    }

    /**
     * A direct player hit may be attributed only when Paper does not name a
     * different causing entity. A non-player causing entity is also a mismatch.
     */
    public static boolean isConsistentPlayerAttribution(
            UUID directPlayerId, boolean hasCausingEntity, UUID causingPlayerId) {
        if (directPlayerId == null) return false;
        return !hasCausingEntity || directPlayerId.equals(causingPlayerId);
    }

    /**
     * A projectile can be attributed only to its actual player shooter.
     * If Paper supplies both shooter and causing entity, they must agree.
     * When the projectile has no shooter, a player causing entity is the
     * only available authoritative attribution.
     */
    public static boolean isConsistentProjectileAttribution(
            UUID projectileShooterId,
            boolean hasProjectileShooter,
            boolean hasCausingEntity,
            UUID causingPlayerId) {
        if (hasProjectileShooter && projectileShooterId == null) return false;
        if (!hasProjectileShooter && projectileShooterId != null) return false;
        if (hasCausingEntity && causingPlayerId == null) return false;
        if (projectileShooterId != null) {
            return !hasCausingEntity || projectileShooterId.equals(causingPlayerId);
        }
        return !hasProjectileShooter && causingPlayerId != null;
    }

    public static boolean isSuccessfulHit(boolean cancelled, double finalDamage) {
        return !cancelled && Double.isFinite(finalDamage) && finalDamage > 0.0;
    }

    public static boolean canEarnMastery(GameMode gameMode) {
        return gameMode == GameMode.SURVIVAL || gameMode == GameMode.ADVENTURE;
    }
}
