package net.therian.core.skills;

import org.junit.jupiter.api.Test;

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

    @Test void progressRequiresAnAcceptedPositiveHitBelowTheCap() {
        assertTrue(WeaponMasteryRules.shouldAwardProgress(false, 2.0, 99));
        assertFalse(WeaponMasteryRules.shouldAwardProgress(true, 2.0, 99));
        assertFalse(WeaponMasteryRules.shouldAwardProgress(false, 0.0, 99));
        assertFalse(WeaponMasteryRules.shouldAwardProgress(false, -1.0, 99));
        assertFalse(WeaponMasteryRules.shouldAwardProgress(false, 2.0, 100));
        assertThrows(IllegalArgumentException.class,
                () -> WeaponMasteryRules.shouldAwardProgress(false, 2.0, 101));
    }

    @Test void masteryIsUnavailableUntilTheProfileSnapshotLoads() {
        assertNull(WeaponMasteryRules.masteryForLoadedProfile(null, "therian:sword"));
        assertEquals(0, WeaponMasteryRules.masteryForLoadedProfile(java.util.Map.of(), "therian:sword"));
        assertEquals(37, WeaponMasteryRules.masteryForLoadedProfile(
                java.util.Map.of("therian:sword", 37), "therian:sword"));
        assertThrows(IllegalArgumentException.class,
                () -> WeaponMasteryRules.masteryForLoadedProfile(java.util.Map.of(), null));
    }
}
