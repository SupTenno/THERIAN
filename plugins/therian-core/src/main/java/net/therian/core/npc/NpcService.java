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

        data.set(previousPersistenceKey, PersistentDataType.BYTE, (byte) (mob.isPersistent() ? 1 : 0));
        data.set(previousDespawnKey, PersistentDataType.BYTE, (byte) (mob.getRemoveWhenFarAway() ? 1 : 0));
        data.set(previousAiKey, PersistentDataType.BYTE, (byte) (mob.hasAI() ? 1 : 0));
        data.set(previousInvulnerabilityKey, PersistentDataType.BYTE, (byte) (mob.isInvulnerable() ? 1 : 0));
        data.set(npcIdKey, PersistentDataType.STRING, definition.id());
        mob.setPersistent(true);
        mob.setRemoveWhenFarAway(false);
        mob.setAI(false);
        mob.setInvulnerable(true);
        return definition;
    }

    public boolean unbind(Mob mob) {
        if (mob == null || !mob.isValid()) return false;
        var data = mob.getPersistentDataContainer();
        if (!data.has(npcIdKey, PersistentDataType.STRING)) return false;

        Byte previousPersistence = data.get(previousPersistenceKey, PersistentDataType.BYTE);
        Byte previousDespawn = data.get(previousDespawnKey, PersistentDataType.BYTE);
        Byte previousAi = data.get(previousAiKey, PersistentDataType.BYTE);
        Byte previousInvulnerability = data.get(previousInvulnerabilityKey, PersistentDataType.BYTE);
        data.remove(npcIdKey);
        data.remove(previousPersistenceKey);
        data.remove(previousDespawnKey);
        data.remove(previousAiKey);
        data.remove(previousInvulnerabilityKey);
        if (previousPersistence != null) mob.setPersistent(previousPersistence == 1);
        if (previousDespawn != null) mob.setRemoveWhenFarAway(previousDespawn == 1);
        if (previousAi != null) mob.setAI(previousAi == 1);
        if (previousInvulnerability != null) mob.setInvulnerable(previousInvulnerability == 1);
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
}
