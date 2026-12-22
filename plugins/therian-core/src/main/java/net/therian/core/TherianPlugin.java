package net.therian.core;

import net.therian.core.command.TherianCommand;
import net.therian.core.items.EquipmentService;
import net.therian.core.items.ItemCatalogLoader;
import net.therian.core.items.ItemIdentityService;
import net.therian.core.items.ItemRegistry;
import net.therian.core.profile.ProfileListener;
import net.therian.core.profile.ProfileService;
import net.therian.core.profile.ProfileStorage;
import net.therian.core.skills.MentorListener;
import net.therian.core.skills.SkillCombatService;
import net.therian.core.skills.SkillRegistry;
import net.therian.core.skills.SkillScrollFactory;
import net.therian.core.skills.SkillScrollListener;
import net.therian.core.skills.TrainingTransactionCoordinator;
import net.therian.core.skills.TrainingTransactionJournal;
import net.therian.core.skills.TrainingTransactionService;
import net.therian.core.skills.WeaponMasteryListener;
import net.therian.core.ui.MainMenuListener;
import net.therian.core.ui.MainMenuService;
import net.therian.core.ui.MenuNavigationState;
import net.therian.core.ui.ProfileMenuListener;
import net.therian.core.ui.ProfileMenuService;
import net.therian.core.ui.SkillMenuListener;
import net.therian.core.ui.SkillMenuService;
import org.bukkit.command.PluginCommand;
import org.bukkit.plugin.java.JavaPlugin;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.logging.Level;

public final class TherianPlugin extends JavaPlugin {
    private ProfileService profiles;
    private SkillCombatService combat;
    private ItemRegistry itemRegistry;
    private ItemIdentityService itemIdentity;
    private TrainingTransactionService trainingTransactions;
    private TrainingTransactionCoordinator trainingCoordinator;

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

        // Lexical normalization alone does not stop a symlink inside the plugin
        // folder from redirecting profile files outside the intended data root.
        try {
            Files.createDirectories(dataDirectory);
            Path realDataDirectory = dataDirectory.toRealPath();
            Path cursor = dataDirectory;
            for (Path segment : dataDirectory.relativize(storagePath)) {
                cursor = cursor.resolve(segment);
                if (Files.isSymbolicLink(cursor)) {
                    throw new IllegalArgumentException(
                            "profiles.directory must not contain symbolic links");
                }
            }
            Files.createDirectories(storagePath);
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

        profiles = new ProfileService(
                new ProfileStorage(storagePath),
                Duration.ofSeconds(shutdownTimeout)
        );

        Path journalPath = dataDirectory.resolve("training-transactions").normalize();
        if (!journalPath.startsWith(dataDirectory) || Files.isSymbolicLink(journalPath)) {
            throw new IllegalArgumentException("training journal path must stay inside the THERIAN data folder");
        }
        trainingTransactions = new TrainingTransactionService(
                new TrainingTransactionJournal(journalPath),
                Duration.ofSeconds(shutdownTimeout)
        );
        trainingCoordinator = new TrainingTransactionCoordinator(this, profiles, trainingTransactions);

        saveResource("items.yml", false);
        try {
            itemRegistry = ItemCatalogLoader.load(
                    getDataFolder().toPath().resolve("items.yml"), getDataFolder().toPath());
        } catch (IOException exception) {
            throw new IllegalStateException("Could not load THERIAN item catalogue", exception);
        }
        itemIdentity = new ItemIdentityService(this, itemRegistry);

        EquipmentService equipment = new EquipmentService(itemIdentity);
        SkillRegistry skills = new SkillRegistry();
        SkillScrollFactory scrolls = new SkillScrollFactory(this);
        MentorListener mentors = new MentorListener(this, profiles, skills, trainingCoordinator);
        combat = new SkillCombatService(this, profiles, equipment);
        SkillScrollListener scrollListener = new SkillScrollListener(
                this, profiles, skills, scrolls, trainingCoordinator);
        WeaponMasteryListener masteryListener = new WeaponMasteryListener(this, profiles);
        MenuNavigationState menuNavigation = new MenuNavigationState();
        ProfileMenuService profileMenus = new ProfileMenuService(this, profiles, menuNavigation);
        SkillMenuService skillMenus = new SkillMenuService(this, profiles, skills, menuNavigation);
        MainMenuService mainMenus = new MainMenuService(profileMenus, skillMenus, menuNavigation);

        getServer().getPluginManager().registerEvents(new ProfileListener(this, profiles), this);
        getServer().getPluginManager().registerEvents(mentors, this);
        getServer().getPluginManager().registerEvents(trainingCoordinator, this);
        getServer().getPluginManager().registerEvents(combat, this);
        getServer().getPluginManager().registerEvents(scrollListener, this);
        getServer().getPluginManager().registerEvents(masteryListener, this);
        getServer().getPluginManager().registerEvents(new ProfileMenuListener(profileMenus, mainMenus), this);
        getServer().getPluginManager().registerEvents(new MainMenuListener(mainMenus, menuNavigation), this);
        getServer().getPluginManager().registerEvents(new SkillMenuListener(mainMenus, skills, skillMenus), this);

        PluginCommand command = getCommand("therian");
        if (command == null) {
            throw new IllegalStateException("Command 'therian' is missing from plugin.yml");
        }
        TherianCommand handler = new TherianCommand(this, profiles, skills, combat, mentors, scrolls,
                profileMenus, mainMenus, skillMenus, trainingCoordinator);
        command.setExecutor(handler);
        command.setTabCompleter(handler);

        // Recover records for players already online when this plugin is enabled.
        for (org.bukkit.entity.Player online : getServer().getOnlinePlayers()) {
            trainingCoordinator.recover(online);
        }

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
        // Prevent new training/recovery work before draining either storage executor.
        if (trainingCoordinator != null) {
            trainingCoordinator.stopAccepting();
        }
        if (profiles != null) {
            try {
                profiles.close();
            } catch (RuntimeException exception) {
                getLogger().log(Level.SEVERE, "Ошибка сохранения профилей при остановке THERIAN Core.", exception);
            }
        }
        if (trainingTransactions != null) {
            try {
                trainingTransactions.close();
            } catch (RuntimeException exception) {
                getLogger().log(Level.SEVERE, "Ошибка завершения журнала транзакций THERIAN.", exception);
            }
        }
        getLogger().info("THERIAN Core остановлен.");
    }
}
