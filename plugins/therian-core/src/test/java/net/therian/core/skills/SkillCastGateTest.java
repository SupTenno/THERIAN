package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class SkillCastGateTest {
    @Test
    void onlyOneRequestForSamePlayerAndSkillCanBePending() {
        SkillCastGate gate = new SkillCastGate();
        String key = UUID.randomUUID() + ":therian:mage/arcane_bolt";

        Object first = gate.begin(key);
        assertNotNull(first);
        assertNull(gate.begin(key));

        gate.complete(key, first);
        Object reopened = gate.begin(key);
        assertNotNull(reopened);
        gate.complete(key, reopened);
    }

    @Test
    void staleCallbackCannotClearNewRequestAfterPlayerQuit() {
        SkillCastGate gate = new SkillCastGate();
        UUID playerId = UUID.randomUUID();
        String key = playerId + ":therian:mage/arcane_bolt";

        Object oldRequest = gate.begin(key);
        gate.removePlayer(playerId);
        Object newRequest = gate.begin(key);

        assertNotNull(oldRequest);
        assertNotNull(newRequest);
        assertNotSame(oldRequest, newRequest);

        gate.complete(key, oldRequest);
        assertNull(gate.begin(key));

        gate.complete(key, newRequest);
        assertNotNull(gate.begin(key));
    }

    @Test
    void removingOnePlayerDoesNotClearAnotherPlayersRequest() {
        SkillCastGate gate = new SkillCastGate();
        UUID firstPlayer = UUID.randomUUID();
        UUID secondPlayer = UUID.randomUUID();
        String firstKey = firstPlayer + ":therian:mage/arcane_bolt";
        String secondKey = secondPlayer + ":therian:mage/arcane_bolt";

        Object first = gate.begin(firstKey);
        Object second = gate.begin(secondKey);
        gate.removePlayer(firstPlayer);

        Object reopenedFirst = gate.begin(firstKey);
        assertNotNull(reopenedFirst);
        assertNull(gate.begin(secondKey));

        gate.complete(firstKey, reopenedFirst);
        gate.complete(secondKey, second);
        gate.complete(firstKey, first);
    }

    @Test
    void clearRemovesAllPendingRequests() {
        SkillCastGate gate = new SkillCastGate();
        String key = UUID.randomUUID() + ":therian:mage/arcane_bolt";
        Object request = gate.begin(key);

        gate.clear();

        Object reopened = gate.begin(key);
        assertNotNull(reopened);
        gate.complete(key, reopened);
        gate.complete(key, request);
    }

    @Test
    void rejectsInvalidKeys() {
        SkillCastGate gate = new SkillCastGate();

        assertThrows(IllegalArgumentException.class, () -> gate.begin(null));
        assertThrows(IllegalArgumentException.class, () -> gate.begin(" "));
    }
}
