package net.therian.core.skills;

import org.bukkit.GameMode;

import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class WeaponMasteryRulesTest {
    @Test void masteryZeroDoesNotIncreaseDamage() {
        assertEquals(1.0, WeaponMasteryRules.damageMultiplier(0), 0.000001);
    }
    @Test void masteryScalesDamageGradually() {
        assertEquals(1.125, WeaponMasteryRules.damageMultiplier(50), 0.000001);
    }
    @Test void masteryIsCappedAtTwentyFivePercent() {
        assertEquals(1.25, WeaponMasteryRules.damageMultiplier(100), 0.000001);
        assertEquals(100, WeaponMasteryRules.masteryFromHit(99, 5));
    }
    @Test void invalidMasteryIsRejected() {
        assertThrows(IllegalArgumentException.class, () -> WeaponMasteryRules.damageMultiplier(-1));
        assertThrows(IllegalArgumentException.class, () -> WeaponMasteryRules.damageMultiplier(101));
        assertThrows(IllegalArgumentException.class, () -> WeaponMasteryRules.masteryFromHit(1, -1));
    }
    @Test void damageScalingUsesMasteryMultiplier() {
        assertEquals(9.0, WeaponMasteryRules.scaleDamage(8.0, 50), 0.000001);
    }
    @Test void damageScalingFallsBackToFiniteBaseWhenBonusWouldOverflow() {
        assertEquals(Double.MAX_VALUE, WeaponMasteryRules.scaleDamage(Double.MAX_VALUE, 100));
    }
    @Test void damageScalingRejectsInvalidBaseDamage() {
        assertThrows(IllegalArgumentException.class, () -> WeaponMasteryRules.scaleDamage(0.0, 10));
        assertThrows(IllegalArgumentException.class, () -> WeaponMasteryRules.scaleDamage(Double.NaN, 10));
    }
    @Test void cancelledHitDoesNotAwardMastery() {
        assertFalse(WeaponMasteryRules.isSuccessfulHit(true, 4.0));
    }
    @Test void zeroOrNonFiniteFinalDamageDoesNotAwardMastery() {
        assertFalse(WeaponMasteryRules.isSuccessfulHit(false, 0.0));
        assertFalse(WeaponMasteryRules.isSuccessfulHit(false, -1.0));
        assertFalse(WeaponMasteryRules.isSuccessfulHit(false, Double.NaN));
        assertFalse(WeaponMasteryRules.isSuccessfulHit(false, Double.POSITIVE_INFINITY));
    }
    @Test void positiveFiniteFinalDamageAwardsMastery() {
        assertTrue(WeaponMasteryRules.isSuccessfulHit(false, 0.5));
    }

    @Test void directHitWithoutCausingEntityIsAccepted() {
        assertTrue(WeaponMasteryRules.isConsistentPlayerAttribution(
                UUID.randomUUID(), false, null));
    }

    @Test void directHitWithSameCausingPlayerIsAccepted() {
        UUID playerId = UUID.randomUUID();
        assertTrue(WeaponMasteryRules.isConsistentPlayerAttribution(playerId, true, playerId));
    }

    @Test void directHitAttributedToAnotherPlayerIsRejected() {
        assertFalse(WeaponMasteryRules.isConsistentPlayerAttribution(
                UUID.randomUUID(), true, UUID.randomUUID()));
    }

    @Test void directHitWithNonPlayerCausingEntityIsRejected() {
        assertFalse(WeaponMasteryRules.isConsistentPlayerAttribution(
                UUID.randomUUID(), true, null));
    }

    @Test void missingDirectPlayerIsRejected() {
        assertFalse(WeaponMasteryRules.isConsistentPlayerAttribution(null, false, null));
    }

    @Test void projectileWithMatchingShooterAndCausingPlayerIsAccepted() {
        UUID shooter = UUID.randomUUID();
        assertTrue(WeaponMasteryRules.isConsistentProjectileAttribution(shooter, true, true, shooter));
    }

    @Test void projectileAttributedToDifferentPlayerIsRejected() {
        assertFalse(WeaponMasteryRules.isConsistentProjectileAttribution(
                UUID.randomUUID(), true, true, UUID.randomUUID()));
    }

    @Test void projectileWithPlayerShooterAndNoCausingEntityIsAccepted() {
        assertTrue(WeaponMasteryRules.isConsistentProjectileAttribution(
                UUID.randomUUID(), true, false, null));
    }

    @Test void projectileWithoutRecordedShooterUsesCausingPlayer() {
        assertTrue(WeaponMasteryRules.isConsistentProjectileAttribution(
                null, false, true, UUID.randomUUID()));
    }

    @Test void nonPlayerProjectileSourceCannotEarnPlayerMastery() {
        assertFalse(WeaponMasteryRules.isConsistentProjectileAttribution(
                null, true, true, UUID.randomUUID()));
    }

    @Test void nonPlayerCausingEntityContradictsPlayerProjectileShooter() {
        assertFalse(WeaponMasteryRules.isConsistentProjectileAttribution(
                UUID.randomUUID(), true, true, null));
    }

    @Test void projectileWithoutAnyPlayerAttributionIsRejected() {
        assertFalse(WeaponMasteryRules.isConsistentProjectileAttribution(null, false, false, null));
    }

    @Test void onlySurvivalAndAdventurePlayersCanEarnWeaponMastery() {
        assertTrue(WeaponMasteryRules.canEarnMastery(GameMode.SURVIVAL));
        assertTrue(WeaponMasteryRules.canEarnMastery(GameMode.ADVENTURE));
        assertFalse(WeaponMasteryRules.canEarnMastery(GameMode.CREATIVE));
        assertFalse(WeaponMasteryRules.canEarnMastery(GameMode.SPECTATOR));
        assertFalse(WeaponMasteryRules.canEarnMastery(null));
    }
}
