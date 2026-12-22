package net.therian.core.npc;

import org.bukkit.NamespacedKey;
import org.bukkit.entity.Mob;
import org.bukkit.persistence.PersistentDataContainer;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.Plugin;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Proxy;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;

import static org.junit.jupiter.api.Assertions.*;

class NpcServiceTest {
    @Test
    void bindAndUnbindRestoreEveryOriginalEntityFlag() {
        Fixture fixture = new Fixture(new EntityFlags(false, true, true, false));
        NpcDefinition definition = fixture.service.bind(fixture.mob, "therian:npc/elder");

        assertEquals("therian:npc/elder", definition.id());
        assertEquals(new EntityFlags(true, false, false, true), fixture.flags.get());
        assertTrue(fixture.data.containsKey(new NamespacedKey(fixture.plugin, "npc_id")));

        assertTrue(fixture.service.unbind(fixture.mob));
        assertEquals(new EntityFlags(false, true, true, false), fixture.flags.get());
        assertTrue(fixture.data.isEmpty());
        assertFalse(fixture.service.unbind(fixture.mob));
    }

    @Test
    void bindRollsBackEntityFlagsAndMetadataWhenApplyingNpcStateFails() {
        Fixture fixture = new Fixture(new EntityFlags(false, true, true, false));
        fixture.failNextAiChange.set(true);

        assertThrows(IllegalStateException.class,
                () -> fixture.service.bind(fixture.mob, "therian:npc/elder"));

        assertEquals(new EntityFlags(false, true, true, false), fixture.flags.get());
        assertTrue(fixture.data.isEmpty());
    }

    @Test
    void failedUnbindRestoresNpcStateAndRetainsBindingForRetry() {
        Fixture fixture = new Fixture(new EntityFlags(false, true, true, false));
        fixture.service.bind(fixture.mob, "therian:npc/elder");
        fixture.failNextAiChange.set(true);

        assertThrows(IllegalStateException.class, () -> fixture.service.unbind(fixture.mob));

        assertEquals(new EntityFlags(true, false, false, true), fixture.flags.get());
        assertTrue(fixture.data.containsKey(new NamespacedKey(fixture.plugin, "npc_id")));
        assertTrue(fixture.service.unbind(fixture.mob));
        assertEquals(new EntityFlags(false, true, true, false), fixture.flags.get());
    }

    @Test
    void bindingCannotTakeOwnershipOfMentorEntities() {
        Fixture fixture = new Fixture(new EntityFlags(false, true, true, false));
        fixture.data.put(new NamespacedKey(fixture.plugin, "mentor_discipline"), "warrior");

        assertThrows(IllegalStateException.class,
                () -> fixture.service.bind(fixture.mob, "therian:npc/elder"));

        assertEquals(new EntityFlags(false, true, true, false), fixture.flags.get());
        assertEquals("warrior", fixture.data.get(new NamespacedKey(fixture.plugin, "mentor_discipline")));
        assertFalse(fixture.data.containsKey(new NamespacedKey(fixture.plugin, "npc_id")));
    }

    @Test
    void unbindRejectsIncompleteMetadataWithoutChangingEntity() {
        Fixture fixture = new Fixture(new EntityFlags(true, false, false, true));
        fixture.data.put(new NamespacedKey(fixture.plugin, "npc_id"), "therian:npc/elder");

        assertThrows(IllegalStateException.class, () -> fixture.service.unbind(fixture.mob));

        assertEquals(new EntityFlags(true, false, false, true), fixture.flags.get());
        assertTrue(fixture.data.containsKey(new NamespacedKey(fixture.plugin, "npc_id")));
    }

    private static final class Fixture {
        private final Plugin plugin;
        private final EntityFlagsState flags;
        private final Map<NamespacedKey, Object> data = new HashMap<>();
        private final AtomicBoolean failNextAiChange = new AtomicBoolean();
        private final Mob mob;
        private final NpcService service;

        private Fixture(EntityFlags initial) {
            plugin = proxy(Plugin.class, (method, args) ->
                    method.equals("getName") ? "THERIAN" : defaultValue(method));
            flags = new EntityFlagsState(initial);
            PersistentDataContainer container = proxy(PersistentDataContainer.class, (method, args) -> {
                NamespacedKey key = (NamespacedKey) args[0];
                return switch (method) {
                    case "has" -> data.containsKey(key);
                    case "get" -> data.get(key);
                    case "set" -> {
                        data.put(key, args[2]);
                        yield null;
                    }
                    case "remove" -> {
                        data.remove(key);
                        yield null;
                    }
                    default -> defaultValue(method);
                };
            });
            mob = proxy(Mob.class, (method, args) -> switch (method) {
                case "isValid" -> true;
                case "getPersistentDataContainer" -> container;
                case "isPersistent" -> flags.get().persistent();
                case "getRemoveWhenFarAway" -> flags.get().removeWhenFarAway();
                case "hasAI" -> flags.get().ai();
                case "isInvulnerable" -> flags.get().invulnerable();
                case "setPersistent" -> { flags.setPersistent((boolean) args[0]); yield null; }
                case "setRemoveWhenFarAway" -> { flags.setDespawn((boolean) args[0]); yield null; }
                case "setAI" -> {
                    if (failNextAiChange.compareAndSet(true, false)) {
                        throw new IllegalStateException("simulated AI update failure");
                    }
                    flags.setAi((boolean) args[0]);
                    yield null;
                }
                case "setInvulnerable" -> { flags.setInvulnerable((boolean) args[0]); yield null; }
                default -> defaultValue(method);
            });
            service = new NpcService(plugin, new NpcRegistry(List.of(
                    new NpcDefinition("therian:npc/elder", "Староста", List.of("Добро пожаловать.")))));
        }
    }

    @FunctionalInterface
    private interface Call {
        Object invoke(String method, Object[] args);
    }

    @SuppressWarnings("unchecked")
    private static <T> T proxy(Class<T> type, Call call) {
        return (T) Proxy.newProxyInstance(type.getClassLoader(), new Class<?>[]{type},
                (instance, method, args) -> {
                    if (method.getDeclaringClass() == Object.class) {
                        return switch (method.getName()) {
                            case "toString" -> type.getSimpleName() + " test proxy";
                            case "hashCode" -> System.identityHashCode(instance);
                            case "equals" -> instance == args[0];
                            default -> null;
                        };
                    }
                    return call.invoke(method.getName(), args == null ? new Object[0] : args);
                });
    }

    private static Object defaultValue(String method) {
        return switch (method) {
            case "isEnabled", "isPrimaryThread", "isPersistent", "isInvulnerable", "hasAI",
                    "getRemoveWhenFarAway", "isValid" -> false;
            case "getName" -> "THERIAN";
            default -> null;
        };
    }

    private record EntityFlags(boolean persistent, boolean removeWhenFarAway, boolean ai,
                               boolean invulnerable) {
    }

    private static final class EntityFlagsState {
        private boolean persistent;
        private boolean removeWhenFarAway;
        private boolean ai;
        private boolean invulnerable;

        private EntityFlagsState(EntityFlags initial) {
            persistent = initial.persistent();
            removeWhenFarAway = initial.removeWhenFarAway();
            ai = initial.ai();
            invulnerable = initial.invulnerable();
        }

        private EntityFlags get() {
            return new EntityFlags(persistent, removeWhenFarAway, ai, invulnerable);
        }

        private void setPersistent(boolean value) { persistent = value; }
        private void setDespawn(boolean value) { removeWhenFarAway = value; }
        private void setAi(boolean value) { ai = value; }
        private void setInvulnerable(boolean value) { invulnerable = value; }
    }
}
