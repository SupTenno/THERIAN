package net.therian.core.skills;

import org.bukkit.entity.Entity;
import org.bukkit.entity.LivingEntity;
import org.bukkit.entity.Monster;
import org.bukkit.entity.Player;
import org.bukkit.entity.Tameable;

/** Paper adapter that classifies Bukkit entities before applying pure combat rules. */
public final class BukkitCombatTargetPolicy {
    private BukkitCombatTargetPolicy() {}

    public static boolean canBeSkillTarget(Entity entity) {
        return CombatTargetPolicy.canBeSkillTarget(classify(entity));
    }

    public static boolean canGrantWeaponMastery(Entity entity) {
        return CombatTargetPolicy.canGrantWeaponMastery(classify(entity));
    }

    static CombatTargetPolicy.Category classify(Entity entity) {
        if (entity == null) return CombatTargetPolicy.Category.UNKNOWN;
        if (entity instanceof Player) return CombatTargetPolicy.Category.PLAYER;
        if (entity instanceof Tameable) return CombatTargetPolicy.Category.TAMEABLE;
        if (entity instanceof Monster) return CombatTargetPolicy.Category.HOSTILE_MOB;
        if (entity instanceof LivingEntity) return CombatTargetPolicy.Category.PASSIVE_OR_NEUTRAL;
        return CombatTargetPolicy.Category.NON_LIVING;
    }
}
