package net.therian.worldgen;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class TherianWorldGenPluginTest {
    @Test
    void acceptsDefaultAndConfiguredContinentGeneratorIds() {
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId(null));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId(""));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId("   "));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId("continent-01"));
        assertTrue(TherianWorldGenPlugin.supportsGeneratorId("CONTINENT-01"));
    }

    @Test
    void rejectsUnknownGeneratorIdsWithoutNeedingBundleInitialization() {
        assertFalse(TherianWorldGenPlugin.supportsGeneratorId("unknown"));
        assertFalse(TherianWorldGenPlugin.supportsGeneratorId("../terrain.bundle"));
        assertFalse(TherianWorldGenPlugin.supportsGeneratorId("continent-02"));
    }
}
