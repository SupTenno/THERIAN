package net.therian.core.skills;

import net.kyori.adventure.text.Component;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.ItemMeta;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.Plugin;

/** Creates server-identifiable skill scrolls. Display names/lore are never trusted. */
public final class SkillScrollFactory {
    private final NamespacedKey skillKey;

    public SkillScrollFactory(Plugin plugin) {
        skillKey = new NamespacedKey(plugin, "skill_scroll_id");
    }

    public ItemStack create(String skillId) {
        ItemStack item = new ItemStack(Material.PAPER);
        ItemMeta meta = item.getItemMeta();
        meta.displayName(Component.text("Свиток умения"));
        meta.lore(java.util.List.of(Component.text(skillId)));
        meta.getPersistentDataContainer().set(skillKey, PersistentDataType.STRING, skillId);
        item.setItemMeta(meta);
        return item;
    }

    public String read(ItemStack item) {
        if (item == null || item.getType() != Material.PAPER || !item.hasItemMeta()) return null;
        return item.getItemMeta().getPersistentDataContainer().get(skillKey, PersistentDataType.STRING);
    }

    public boolean isScroll(ItemStack item) { return read(item) != null; }
}
