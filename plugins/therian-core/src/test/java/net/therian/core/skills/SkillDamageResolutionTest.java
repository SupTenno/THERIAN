package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class SkillDamageResolutionTest {
    @Test
    void acceptsOnlyObservedUncancelledPositiveDamage() {
        SkillDamageResolution resolution = new SkillDamageResolution();

        assertFalse(resolution.accepted());
        resolution.observe(false, 4.0);
        assertTrue(resolution.accepted());
    }

    @Test
    void cancelledProtectionEventDoesNotResolveAsAcceptedDamage() {
        SkillDamageResolution resolution = new SkillDamageResolution();

        resolution.observe(true, 4.0);

        assertFalse(resolution.accepted());
    }

    @Test
    void zeroOrNegativeFinalDamageDoesNotResolveAsAcceptedDamage() {
        SkillDamageResolution resolution = new SkillDamageResolution();

        resolution.observe(false, 0.0);
        assertFalse(resolution.accepted());

        resolution.observe(false, -1.0);
        assertFalse(resolution.accepted());
    }
    @Test
    void rejectsNonFiniteFinalDamage() {
        SkillDamageResolution resolution = new SkillDamageResolution();

        resolution.observe(false, Double.NaN);
        assertFalse(resolution.accepted());

        resolution.observe(false, Double.POSITIVE_INFINITY);
        assertFalse(resolution.accepted());

        resolution.observe(false, Double.NEGATIVE_INFINITY);
        assertFalse(resolution.accepted());
    }

}
