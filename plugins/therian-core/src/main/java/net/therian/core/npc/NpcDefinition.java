package net.therian.core.npc;

import java.util.List;

/** Immutable, data-driven definition for one named world NPC. */
public record NpcDefinition(String id, String displayName, List<String> dialogue) {
    public NpcDefinition {
        if (id == null || !id.matches("[a-z0-9_.-]+:[a-z0-9_./-]+")) {
            throw new IllegalArgumentException("NPC ID must be a valid namespaced ID");
        }
        if (displayName == null || displayName.isBlank() || displayName.length() > 64) {
            throw new IllegalArgumentException("NPC display name must contain 1..64 characters");
        }
        if (dialogue == null || dialogue.isEmpty() || dialogue.size() > 8) {
            throw new IllegalArgumentException("NPC dialogue must contain 1..8 lines");
        }
        dialogue = List.copyOf(dialogue);
        for (String line : dialogue) {
            if (line == null || line.isBlank() || line.length() > 256) {
                throw new IllegalArgumentException("NPC dialogue lines must contain 1..256 characters");
            }
        }
    }
}
