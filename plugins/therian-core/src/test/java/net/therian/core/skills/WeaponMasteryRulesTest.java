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
    @Test void masteryGainStopsAtCap() {
        assertTrue(WeaponMasteryRules.canGain(99));
        assertFalse(WeaponMasteryRules.canGain(100));
        assertThrows(IllegalArgumentException.class, () -> WeaponMasteryRules.canGain(-1));
        assertThrows(IllegalArgumentException.class, () -> WeaponMasteryRules.canGain(101));
    }

}
