package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import java.util.Map;
import java.util.OptionalInt;

import static org.junit.jupiter.api.Assertions.*;

class WeaponMasteryProfileReadinessTest {
    @Test
    void missingSnapshotDoesNotPretendMasteryIsZero() {
        assertEquals(OptionalInt.empty(), WeaponMasteryReadiness.loadedMastery(null, "therian:sword"));
    }

    @Test
    void loadedEmptySnapshotMeansZeroMastery() {
        assertEquals(OptionalInt.of(0), WeaponMasteryListener.loadedMastery(Map.of(), "therian:sword"));
    }

    @Test
    void loadedSnapshotReturnsStoredFamilyMastery() {
        Map<String, Integer> values = Map.of("therian:sword", 42);
        assertEquals(OptionalInt.of(42), WeaponMasteryListener.loadedMastery(values, "therian:sword"));
        assertEquals(OptionalInt.of(0), WeaponMasteryListener.loadedMastery(values, "therian:axe"));
    }
}
