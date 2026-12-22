package net.therian.core.skills;

import java.util.Map;
import java.util.OptionalInt;

/** Distinguishes an unloaded mastery snapshot from a loaded profile with zero mastery. */
final class WeaponMasteryReadiness {
    private WeaponMasteryReadiness() {
    }

    static OptionalInt loadedMastery(Map<String, Integer> values, String familyId) {
        if (values == null) return OptionalInt.empty();
        return OptionalInt.of(values.getOrDefault(familyId, 0));
    }
}
