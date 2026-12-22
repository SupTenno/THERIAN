package net.therian.core.skills;

import org.bukkit.Material;
import org.bukkit.inventory.ItemStack;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;

class WeaponMasteryProjectileSourceTest {

    @Test
    void prefersTheExactBowItemFromTheShootEvent() {
        ItemStack eventBow = new ItemStack(Material.CROSSBOW);
        ItemStack currentHand = new ItemStack(Material.BOW);

        assertSame(eventBow, WeaponMasteryListener.resolveBowItem(eventBow, currentHand));
    }

    @Test
    void fallsBackToTheHandUsedByTheShootEventWhenBowIsNull() {
        ItemStack offHandCrossbow = new ItemStack(Material.CROSSBOW);

        assertSame(offHandCrossbow, WeaponMasteryListener.resolveBowItem(null, offHandCrossbow));
    }

    @Test
    void treatsAirAsMissingBowData() {
        ItemStack air = new ItemStack(Material.AIR);
        ItemStack handBow = new ItemStack(Material.BOW);

        assertSame(handBow, WeaponMasteryListener.resolveBowItem(air, handBow));
        assertNull(WeaponMasteryListener.resolveBowItem(null, air));
    }
}
