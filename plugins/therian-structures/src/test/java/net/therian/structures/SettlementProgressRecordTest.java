package net.therian.structures;

import org.bukkit.configuration.file.YamlConfiguration;
import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class SettlementProgressRecordTest {

    @Test
    void requiresExplicitBooleanBuildingInProgressMarker() {
        YamlConfiguration missing = new YamlConfiguration();
        assertThrows(IllegalStateException.class,
                () -> SettlementProgressRecord.requireBuildingInProgress(missing));

        YamlConfiguration malformed = new YamlConfiguration();
        malformed.set("building_in_progress", "false");
        assertThrows(IllegalStateException.class,
                () -> SettlementProgressRecord.requireBuildingInProgress(malformed));

        YamlConfiguration inProgress = new YamlConfiguration();
        inProgress.set("building_in_progress", true);
        assertTrue(SettlementProgressRecord.requireBuildingInProgress(inProgress));

        YamlConfiguration idle = new YamlConfiguration();
        idle.set("building_in_progress", false);
        assertFalse(SettlementProgressRecord.requireBuildingInProgress(idle));
    }

    @Test
    void acceptsValidCheckpointMetadata() {
        UUID worldId = UUID.randomUUID();
        String hash = "a".repeat(64);

        SettlementProgressRecord record = SettlementProgressRecord.validate(
                hash, worldId.toString(), 3, 120, false, false);

        assertEquals(hash, record.planHash());
        assertEquals(worldId, record.worldId());
        assertEquals(3, record.nextBuilding());
        assertEquals(120, record.nextRoad());
    }

    @Test
    void rejectsMalformedHashAndNonCanonicalWorldUuid() {
        assertThrows(IllegalArgumentException.class,
                () -> SettlementProgressRecord.validate("not-a-hash", UUID.randomUUID().toString(), 0, 0, false, false));
        assertThrows(IllegalArgumentException.class,
                () -> SettlementProgressRecord.validate("a".repeat(64), "1-1-1-1-1", 0, 0, false, false));
    }

    @Test
    void rejectsCompletedCheckpointWithBuildingStillInProgress() {
        assertThrows(IllegalArgumentException.class,
                () -> SettlementProgressRecord.validate(
                        "c".repeat(64), UUID.randomUUID().toString(), 1, 0, true, true));
    }

    @Test
    void rejectsNegativeIndexes() {
        String hash = "b".repeat(64);
        String worldId = UUID.randomUUID().toString();

        assertThrows(IllegalArgumentException.class,
                () -> SettlementProgressRecord.validate(hash, worldId, -1, 0, false, false));
        assertThrows(IllegalArgumentException.class,
                () -> SettlementProgressRecord.validate(hash, worldId, 0, -1, false, false));
    }

    @Test
    void validatesProgressAgainstExecutionOrder() {
        SettlementProgressRecord.validateForPlan(1, 0, false, false, 3, 120);
        SettlementProgressRecord.validateForPlan(3, 12, false, false, 3, 120);
        SettlementProgressRecord.validateForPlan(3, 120, true, false, 3, 120);
        SettlementProgressRecord.validateForPlan(1, 0, false, true, 3, 120);

        assertThrows(IllegalStateException.class,
                () -> SettlementProgressRecord.validateForPlan(1, 2, false, false, 3, 120));
        assertThrows(IllegalStateException.class,
                () -> SettlementProgressRecord.validateForPlan(1, 1, false, true, 3, 120));
        assertThrows(IllegalStateException.class,
                () -> SettlementProgressRecord.validateForPlan(4, 0, false, false, 3, 120));
        assertThrows(IllegalStateException.class,
                () -> SettlementProgressRecord.validateForPlan(3, 121, false, false, 3, 120));
        assertThrows(IllegalStateException.class,
                () -> SettlementProgressRecord.validateForPlan(3, 119, true, false, 3, 120));
        assertThrows(IllegalStateException.class,
                () -> SettlementProgressRecord.validateForPlan(3, 120, true, true, 3, 120));
    }
}
