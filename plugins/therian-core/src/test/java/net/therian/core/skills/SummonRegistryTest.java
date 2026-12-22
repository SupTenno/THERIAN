package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class SummonRegistryTest {
    @Test
    void keepsAtMostOneSummonPerOwner() {
        SummonRegistry<Object> registry = new SummonRegistry<>();
        UUID owner = UUID.randomUUID();
        Object first = new Object();
        Object replacement = new Object();

        assertNull(registry.replace(owner, first));
        assertSame(first, registry.replace(owner, replacement));
        assertSame(replacement, registry.get(owner));
        assertEquals(1, registry.size());
    }

    @Test
    void deathOfReplacedSummonDoesNotRemoveCurrentSummon() {
        SummonRegistry<Object> registry = new SummonRegistry<>();
        UUID owner = UUID.randomUUID();
        Object oldSummon = new Object();
        Object currentSummon = new Object();
        registry.replace(owner, oldSummon);
        registry.replace(owner, currentSummon);

        assertFalse(registry.removeEntity(oldSummon));
        assertSame(currentSummon, registry.get(owner));
        assertTrue(registry.removeEntity(currentSummon));
        assertNull(registry.get(owner));
    }

    @Test
    void ownerRemovalAndShutdownClearAllSummons() {
        SummonRegistry<Object> registry = new SummonRegistry<>();
        UUID firstOwner = UUID.randomUUID();
        UUID secondOwner = UUID.randomUUID();
        Object first = new Object();
        Object second = new Object();
        registry.replace(firstOwner, first);
        registry.replace(secondOwner, second);

        assertSame(first, registry.remove(firstOwner));
        assertEquals(1, registry.size());
        assertTrue(registry.all().contains(second));

        registry.clear();
        assertTrue(registry.all().isEmpty());
        assertEquals(0, registry.size());
    }

    @Test
    void rejectsNullOwnerOrSummon() {
        SummonRegistry<Object> registry = new SummonRegistry<>();

        assertThrows(IllegalArgumentException.class, () -> registry.replace(null, new Object()));
        assertThrows(IllegalArgumentException.class, () -> registry.replace(UUID.randomUUID(), null));
    }
}
