package net.therian.core;

import net.therian.core.command.TherianCommand;
import net.therian.core.items.EquipmentService;
import net.therian.core.items.ItemCatalogLoader;
import net.therian.core.items.ItemIdentityService;
import net.therian.core.items.ItemRegistry;
import net.therian.core.profile.ProfileListener;
import net.therian.core.profile.ProfileService;
import net.therian.core.profile.ProfileStorage;
import net.therian.core.storage.PathSafety;
import net.therian.core.skills.MentorListener;
import net.therian.core.skills.SkillCombatService;
import net.therian.core.skills.SkillRegistry;
import net.therian.core.skills.SkillScrollFactory;
import net.therian.core.skills.SkillScrollListener;
import net.therian.core.skills.WeaponMasteryListener;
import net.therian.core.ui.ProfileMenuListener;
import net.therian.core.ui.ProfileMenuService;
import org.bukkit.command.PluginCommand;
import org.bukkit.plugin.java.JavaPlugin;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.time.Duration;
import java.util.logging.Level;

public final class TherianPlugin extends JavaPlugin {
    private ProfileService profiles;
    private SkillCombatService combat;
    private MentorListener mentors;
    private SkillScrollListener scrollListener;
    private ItemRegistry itemRegistry;
    private ItemIdentityService itemIdentity;

    @Override
    public void onEnable() {
        Path dataDirectory = getDataFolder().toPath().toAbsolutePath().normalize();
        try {
            // Check before saveDefaultConfig writes the first plugin-owned file.
            PathSafety.rejectSymbolicLinks(dataDirectory);
        } catch (IOException exception) {
            throw new IllegalStateException("THERIAN data directory contains a symbolic link", exception);
        }

        saveDefaultConfig();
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

        // Validate the whole absolute path, including the plugin data directory
        // itself and its ancestors, before creating or opening profile storage.
        try {
            PathSafety.rejectSymbolicLinks(dataDirectory);
            Files.createDirectories(dataDirectory);
            PathSafety.rejectSymbolicLinks(dataDirectory);
            if (!Files.isDirectory(dataDirectory, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("THERIAN data path is not a regular directory");
            }
            Path realDataDirectory = dataDirectory.toRealPath();

            PathSafety.rejectSymbolicLinks(storagePath);
            Files.createDirectories(storagePath);
            PathSafety.rejectSymbolicLinks(storagePath);
            if (!Files.isDirectory(storagePath, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("Profile storage path is not a regular directory");
            }
            Path realStoragePath = storagePath.toRealPath();
            if (!realStoragePath.startsWith(realDataDirectory)) {
                throw new IllegalArgumentException(
                        "profiles.directory must resolve inside the THERIAN data folder");
            }
            storagePath = realStoragePath;
        } catch (IOException exception) {
            throw new IllegalStateException("Could not validate the THERIAN profile storage directory", exception);
        }

        long shutdownTimeout = getConfig().getLong("profiles.shutdown-timeout-seconds", 30L);
        if (shutdownTimeout < 5 || shutdownTimeout > 120) {
            getLogger().warning("profiles.shutdown-timeout-seconds вне диапазона 5..120; используется 30.");
            shutdownTimeout = 30;
        }

        saveResource("items.yml", false);
        try {
            itemRegistry = ItemCatalogLoader.load(
                    getDataFolder().toPath().resolve("items.yml"), getDataFolder().toPath());
        } catch (IOException exception) {
            throw new IllegalStateException("Could not load THERIAN item catalogue", exception);
        }
        itemIdentity = new ItemIdentityService(this, itemRegistry);

        // Resolve required plugin metadata and validate in-memory catalogues before
        // starting the profile storage executor. Failed enable must not leak a worker.
        PluginCommand command = getCommand("therian");
        if (command == null) {
            throw new IllegalStateException("Command 'therian' is missing from plugin.yml");
        }

        EquipmentService equipment = new EquipmentService(itemIdentity);
        SkillRegistry skills = new SkillRegistry();
        SkillScrollFactory scrolls = new SkillScrollFactory(this);

        profiles = new ProfileService(
                new ProfileStorage(storagePath),
                Duration.ofSeconds(shutdownTimeout)
        );

        mentors = new MentorListener(this, profiles, skills);
        combat = new SkillCombatService(this, profiles, equipment);
        scrollListener = new SkillScrollListener(this, profiles, skills, scrolls);
        WeaponMasteryListener masteryListener = new WeaponMasteryListener(this, profiles, itemIdentity);
        ProfileMenuService profileMenus = new ProfileMenuService(this, profiles);

        getServer().getPluginManager().registerEvents(new ProfileListener(this, profiles), this);
        getServer().getPluginManager().registerEvents(mentors, this);
        getServer().getPluginManager().registerEvents(combat, this);
        getServer().getPluginManager().registerEvents(scrollListener, this);
        getServer().getPluginManager().registerEvents(masteryListener, this);
        getServer().getPluginManager().registerEvents(new ProfileMenuListener(profileMenus), this);

        TherianCommand handler = new TherianCommand(this, profiles, skills, combat, mentors, scrolls, profileMenus);
        command.setExecutor(handler);
        command.setTabCompleter(handler);

        getLogger().info("THERIAN Core " + getPluginMeta().getVersion() + " загружен.");
    }

    /** Registry for server-owned item definitions; register content before issuing items. */
    public ItemRegistry getItemRegistry() {
        if (itemRegistry == null) {
            throw new IllegalStateException("THERIAN item registry is not initialized");
        }
        return itemRegistry;
    }

    /** Creates and resolves item stacks carrying persistent THERIAN item IDs. */
    public ItemIdentityService getItemIdentityService() {
        if (itemIdentity == null) {
            throw new IllegalStateException("THERIAN item identity service is not initialized");
        }
        return itemIdentity;
    }

    @Override
    public void onDisable() {
        if (combat != null) {
            combat.close();
        }

        boolean profileOperationsDrained = false;
        if (profiles != null) {
            try {
                // Drain accepted persistence operations before resolving resource escrow.
                profiles.close();
                profileOperationsDrained = true;
            } catch (RuntimeException exception) {
                getLogger().log(Level.SEVERE, "Остановка THERIAN Core завершилась с ошибками.", exception);
            }
        }

        // These methods run on the server thread. Only confirmed failed saves
        // are refunded; unknown outcomes are retained in logs to avoid duplication.
        if (scrollListener != null) {
            scrollListener.close();
        }
        if (mentors != null) {
            mentors.close();
        }

        if (profileOperationsDrained) {
            getLogger().info("THERIAN Core остановлен.");
        }
    }
}
