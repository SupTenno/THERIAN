package net.therian.core;

import net.kyori.adventure.text.Component;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.plugin.java.JavaPlugin;
import org.jetbrains.annotations.NotNull;

public final class TherianPlugin extends JavaPlugin {

    @Override
    public void onEnable() {
        getLogger().info("THERIAN Core " + getPluginMeta().getVersion() + " загружен.");
    }

    @Override
    public void onDisable() {
        getLogger().info("THERIAN Core остановлен.");
    }

    @Override
    public boolean onCommand(
            @NotNull CommandSender sender,
            @NotNull Command command,
            @NotNull String label,
            @NotNull String[] args
    ) {
        if (!command.getName().equalsIgnoreCase("therian")) {
            return false;
        }

        sender.sendMessage(Component.text(
                "THERIAN Core " + getPluginMeta().getVersion() + " — Paper 1.21.11"
        ));
        return true;
    }
}
