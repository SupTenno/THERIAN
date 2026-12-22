package net.therian.core.skills;

import org.bukkit.entity.Enemy;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Tameable;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Proxy;

import static org.junit.jupiter.api.Assertions.assertEquals;

class BukkitCombatTargetPolicyTest {
    @Test
    void enemyMarkerIncludesHostileEntitiesOutsideMonsterInterface() {
        Entity enemy = proxy(Enemy.class);

        assertEquals(
                CombatTargetPolicy.Category.HOSTILE_MOB,
                BukkitCombatTargetPolicy.classify(enemy));
    }

    @Test
    void tameablesRemainExcludedBeforeEnemyClassification() {
        Entity tameable = proxy(Tameable.class);

        assertEquals(
                CombatTargetPolicy.Category.TAMEABLE,
                BukkitCombatTargetPolicy.classify(tameable));
    }

    private static Entity proxy(Class<?> type) {
        return (Entity) Proxy.newProxyInstance(
                type.getClassLoader(),
                new Class<?>[]{type},
                (proxy, method, arguments) -> null);
    }
}
