package net.therian.core.npc;

import org.bukkit.NamespacedKey;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Mob;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.Plugin;

import java.util.List;

/** Binds an NPC definition to an existing persistent world mob using entity PDC. */
public final class NpcService {
    private final NpcRegistry registry;
    private final NamespacedKey npcIdKey;
    private final NamespacedKey previousPersistenceKey;
    private final NamespacedKey previousDespawnKey;
    private final NamespacedKey previousAiKey;
    private final NamespacedKey previousInvulnerabilityKey;
    private final NamespacedKey mentorKey;

    public NpcService(Plugin plugin, NpcRegistry registry) {
        if (plugin == null || registry == null) {
            throw new IllegalArgumentException("Plugin and NPC registry are required");
        }
        this.registry = registry;
        this.npcIdKey = new NamespacedKey(plugin, "npc_id");
        this.previousPersistenceKey = new NamespacedKey(plugin, "npc_previous_persistence");
        this.previousDespawnKey = new NamespacedKey(plugin, "npc_previous_despawn");
        this.previousAiKey = new NamespacedKey(plugin, "npc_previous_ai");
        this.previousInvulnerabilityKey = new NamespacedKey(plugin, "npc_previous_invulnerability");
        this.mentorKey = new NamespacedKey(plugin, "mentor_discipline");
    }

    public NpcDefinition bind(Mob mob, String id) {
        if (mob == null || !mob.isValid()) {
            throw new IllegalArgumentException("A valid mob must be selected");
        }
        NpcDefinition definition = registry.get(id);
        if (definition == null) {
            throw new IllegalArgumentException("Unknown NPC ID: " + id);
        }
        var data = mob.getPersistentDataContainer();
        if (data.has(mentorKey, PersistentDataType.STRING)) {
            throw new IllegalStateException("Mentor entities are managed by the mentor subsystem");
        }
        if (data.has(npcIdKey, PersistentDataType.STRING)) {
            throw new IllegalStateException("This entity is already bound to an NPC definition");
        }

        EntityState previous = capture(mob);
        try {
            applyNpcState(mob);
            data.set(previousPersistenceKey, PersistentDataType.BYTE, flag(previous.persistent()));
            data.set(previousDespawnKey, PersistentDataType.BYTE, flag(previous.removeWhenFarAway()));
            data.set(previousAiKey, PersistentDataType.BYTE, flag(previous.ai()));
            data.set(previousInvulnerabilityKey, PersistentDataType.BYTE, flag(previous.invulnerable()));
            data.set(npcIdKey, PersistentDataType.STRING, definition.id());
        } catch (RuntimeException exception) {
            try {
                clearBindingData(data);
            } catch (RuntimeException cleanupFailure) {
                exception.addSuppressed(cleanupFailure);
            }
            try {
                apply(mob, previous);
            } catch (RuntimeException rollbackFailure) {
                exception.addSuppressed(rollbackFailure);
            }
            throw new IllegalStateException("Could not bind NPC; the entity state was rolled back where possible",
                    exception);
        }
        return definition;
    }

    public boolean unbind(Mob mob) {
        if (mob == null || !mob.isValid()) return false;
        var data = mob.getPersistentDataContainer();
        if (!data.has(npcIdKey, PersistentDataType.STRING)) return false;

        EntityState previous = readPreviousState(data);
        EntityState npcState = capture(mob);
        try {
            apply(mob, previous);
        } catch (RuntimeException exception) {
            try {
                apply(mob, npcState);
            } catch (RuntimeException rollbackFailure) {
                exception.addSuppressed(rollbackFailure);
            }
            throw new IllegalStateException("Could not restore the entity state; NPC binding was retained",
                    exception);
        }

        // The binding marker is removed last so a failed flag restoration never
        // leaves an entity looking unbound while it is still in NPC mode.
        clearBindingData(data);
        return true;
    }

    public NpcDefinition resolve(Entity entity) {
        if (entity == null || !entity.isValid()) return null;
        var data = entity.getPersistentDataContainer();
        if (data.has(mentorKey, PersistentDataType.STRING)) return null;
        String id = data.get(npcIdKey, PersistentDataType.STRING);
        return registry.get(id);
    }

    public List<NpcDefinition> definitions() {
        return registry.all();
    }

    private EntityState readPreviousState(
            org.bukkit.persistence.PersistentDataContainer data) {
        Byte persistent = data.get(previousPersistenceKey, PersistentDataType.BYTE);
        Byte despawn = data.get(previousDespawnKey, PersistentDataType.BYTE);
        Byte ai = data.get(previousAiKey, PersistentDataType.BYTE);
        Byte invulnerable = data.get(previousInvulnerabilityKey, PersistentDataType.BYTE);
        if (!validFlag(persistent) || !validFlag(despawn) || !validFlag(ai) || !validFlag(invulnerable)) {
            throw new IllegalStateException(
                    "NPC binding metadata is incomplete or corrupt; refusing to change entity flags");
        }
        return new EntityState(persistent == 1, despawn == 1, ai == 1, invulnerable == 1);
    }

    private static boolean validFlag(Byte value) {
        return value != null && (value == 0 || value == 1);
    }

    private static byte flag(boolean value) {
        return (byte) (value ? 1 : 0);
    }

    private static EntityState capture(Mob mob) {
        return new EntityState(mob.isPersistent(), mob.getRemoveWhenFarAway(),
                mob.hasAI(), mob.isInvulnerable());
    }

    private static void applyNpcState(Mob mob) {
        mob.setPersistent(true);
        mob.setRemoveWhenFarAway(false);
        mob.setAI(false);
        mob.setInvulnerable(true);
    }

    private static void apply(Mob mob, EntityState state) {
        mob.setPersistent(state.persistent());
        mob.setRemoveWhenFarAway(state.removeWhenFarAway());
        mob.setAI(state.ai());
        mob.setInvulnerable(state.invulnerable());
    }

    private void clearBindingData(org.bukkit.persistence.PersistentDataContainer data) {
        data.remove(previousPersistenceKey);
        data.remove(previousDespawnKey);
        data.remove(previousAiKey);
        data.remove(previousInvulnerabilityKey);
        data.remove(npcIdKey);
    }

    private record EntityState(boolean persistent, boolean removeWhenFarAway, boolean ai,
                               boolean invulnerable) {
    }
}
