package net.therian.core;

import net.therian.core.command.TherianCommand;
import net.therian.core.profile.ProfileListener;
import net.therian.core.profile.ProfileService;
import net.therian.core.profile.ProfileStorage;
import net.therian.core.ui.MainMenuListener;
import net.therian.core.ui.MainMenuService;
import net.therian.core.ui.ProfileMenuListener;
import net.therian.core.ui.ProfileMenuService;
import org.bukkit.command.PluginCommand;
import org.bukkit.plugin.java.JavaPlugin;

import java.nio.file.Path;
import java.time.Duration;
import java.util.logging.Level;

public final class TherianPlugin extends JavaPlugin {
    private ProfileService profiles;

    @Override
    public void onEnable() {
        saveDefaultConfig();

        Path dataDirectory = getDataFolder().toPath().toAbsolutePath().normalize();
        String storageDirectory = getConfig().getString("profiles.directory", "players");
        if (storageDirectory == null || storageDirectory.isBlank()) {
            throw new IllegalArgumentException("profiles.directory must not be empty");
        }
        Path configuredDirectory = Path.of(storageDirectory);
        if (configuredDirectory.isAbsolute()) {
            throw new IllegalArgumentException("profiles.directory must be a relative path");
        }
        Path storagePath = dataDirectory.resolve(configuredDirectory).normalize();
        if (!storagePath.startsWith(dataDirectory)) {
            throw new IllegalArgumentException("profiles.directory must stay inside the THERIAN data folder");
        }

        long shutdownTimeout = getConfig().getLong("profiles.shutdown-timeout-seconds", 30L);
        if (shutdownTimeout < 5 || shutdownTimeout > 120) {
            getLogger().warning("profiles.shutdown-timeout-seconds вне диапазона 5..120; используется 30.");
            shutdownTimeout = 30;
        }

        profiles = new ProfileService(
                new ProfileStorage(storagePath),
                Duration.ofSeconds(shutdownTimeout)
        );

        getServer().getPluginManager().registerEvents(new ProfileListener(this, profiles), this);
        ProfileMenuService profileMenus = new ProfileMenuService(this, profiles);
        MainMenuService mainMenus = new MainMenuService(profileMenus);
        getServer().getPluginManager().registerEvents(new ProfileMenuListener(mainMenus), this);
        getServer().getPluginManager().registerEvents(new MainMenuListener(mainMenus), this);
        PluginCommand command = getCommand("therian");
        if (command == null) {
            throw new IllegalStateException("Command 'therian' is missing from plugin.yml");
        }
        TherianCommand handler = new TherianCommand(this, profiles, profileMenus, mainMenus);
        command.setExecutor(handler);
        command.setTabCompleter(handler);

        getLogger().info("THERIAN Core " + getPluginMeta().getVersion() + " загружен.");
    }

    @Override
    public void onDisable() {
        if (profiles == null) {
            return;
        }
        try {
            profiles.close();
            getLogger().info("THERIAN Core остановлен.");
        } catch (RuntimeException exception) {
            getLogger().log(Level.SEVERE, "Остановка THERIAN Core завершилась с ошибками.", exception);
        }
    }
}
