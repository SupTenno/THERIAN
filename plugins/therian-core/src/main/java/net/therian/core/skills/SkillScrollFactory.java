package net.therian.core.skills;

import net.kyori.adventure.text.Component;
import net.therian.core.BukkitThreadGuard;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.ItemMeta;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.Plugin;

/** Creates server-identifiable skill scrolls. Display names and lore are never trusted. */
public final class SkillScrollFactory {
    private final NamespacedKey skillKey;

    public SkillScrollFactory(Plugin plugin) {
        skillKey = new NamespacedKey(plugin, "skill_scroll_id");
    }

    public ItemStack create(String skillId) {
        BukkitThreadGuard.requirePrimaryThread("SkillScrollFactory");
        if (skillId == null || !skillId.matches("[a-z0-9_.-]+:[a-z0-9_./-]+")) {
            throw new IllegalArgumentException("Skill scroll ID must be a namespaced ID");
        }
        ItemStack item = new ItemStack(Material.PAPER);
        ItemMeta meta = item.getItemMeta();
        if (meta == null) throw new IllegalStateException("Paper did not provide scroll item metadata");
        meta.displayName(Component.text("Свиток умения"));
        meta.lore(java.util.List.of(Component.text(skillId)));
        meta.getPersistentDataContainer().set(skillKey, PersistentDataType.STRING, skillId);
        if (!item.setItemMeta(meta)) {
            throw new IllegalStateException("Could not apply skill scroll metadata");
        }
        return item;
    }

    public String read(ItemStack item) {
        SkillBukkitThreadGuard.requirePrimaryThread(Bukkit.isPrimaryThread());
        if (item == null || item.getType() != Material.PAPER || !item.hasItemMeta()) return null;
        ItemMeta meta = item.getItemMeta();
        return meta == null ? null
                : meta.getPersistentDataContainer().get(skillKey, PersistentDataType.STRING);
    }
}
