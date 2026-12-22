package net.therian.core.npc;

import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerInteractEntityEvent;
import org.bukkit.inventory.EquipmentSlot;

public final class NpcInteractionListener implements Listener {
    private final NpcService npcs;

    public NpcInteractionListener(NpcService npcs) {
        if (npcs == null) throw new IllegalArgumentException("NPC service is required");
        this.npcs = npcs;
    }

    @EventHandler(ignoreCancelled = true)
    public void onNpcInteract(PlayerInteractEntityEvent event) {
        if (event.getHand() != EquipmentSlot.HAND) return;
        NpcDefinition definition = npcs.resolve(event.getRightClicked());
        if (definition == null) return;

        event.setCancelled(true);
        event.getPlayer().sendMessage(Component.text(definition.displayName(), NamedTextColor.GOLD));
        for (String line : definition.dialogue()) {
            event.getPlayer().sendMessage(Component.text(line, NamedTextColor.WHITE));
        }
    }
}
