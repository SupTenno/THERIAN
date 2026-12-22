package net.therian.core;

import net.therian.core.command.TherianCommand;
import net.therian.core.profile.ProfileListener;
import net.therian.core.profile.ProfileService;
import net.therian.core.profile.ProfileStorage;
import net.therian.core.skills.MentorListener;
import net.therian.core.skills.SkillCombatService;
import net.therian.core.skills.SkillRegistry;
import net.therian.core.skills.SkillScrollFactory;
import net.therian.core.skills.SkillScrollListener;
import net.therian.core.skills.TrainingTransactionJournal;
import net.therian.core.skills.TrainingTransactionService;
import net.therian.core.skills.TrainingTransactionCoordinator;
import net.therian.core.ui.MainMenuListener;
import net.therian.core.ui.MainMenuService;
import net.therian.core.ui.MenuNavigationTracker;
import net.therian.core.ui.ProfileMenuListener;
import net.therian.core.ui.ProfileMenuService;
import net.therian.core.ui.SkillMenuListener;
import net.therian.core.ui.SkillMenuService;
import net.therian.core.skills.WeaponMasteryListener;
import org.bukkit.command.PluginCommand;
import org.bukkit.plugin.java.JavaPlugin;

import java.nio.file.Path;
import java.time.Duration;
import java.util.logging.Level;

public final class TherianPlugin extends JavaPlugin {
    private ProfileService profiles;
    private TrainingTransactionService trainingTransactions;
    private TrainingTransactionCoordinator trainingCoordinator;
    private SkillCombatService combat;

    @Override
    public void onEnable() {
        saveDefaultConfig();

        // Validate plugin.yml before creating services or registering listeners.
        PluginCommand command = getCommand("therian");
        if (command == null) {
            throw new IllegalStateException("Command 'therian' is missing from plugin.yml");
        }

        Path dataDirectory = getDataFolder().toPath().toAbsolutePath().normalize();
        String storageDirectory = getConfig().getString("profiles.directory", "players");
        Path storagePath;
        Path transactionJournalPath;
        try {
            storagePath = PluginDataPaths.resolveDirectory(dataDirectory, storageDirectory);
            transactionJournalPath = PluginDataPaths.resolveDirectory(dataDirectory, "training-transactions");
        } catch (java.io.IOException | IllegalArgumentException exception) {
            throw new IllegalStateException("Invalid THERIAN data directory configuration", exception);
        }

        long shutdownTimeout = getConfig().getLong("profiles.shutdown-timeout-seconds", 30L);
        if (shutdownTimeout < 5 || shutdownTimeout > 120) {
            getLogger().warning("profiles.shutdown-timeout-seconds вне диапазона 5..120; используется 30.");
            shutdownTimeout = 30;
        }

        Duration storageShutdownTimeout = Duration.ofSeconds(shutdownTimeout);
        profiles = new ProfileService(
                new ProfileStorage(storagePath),
                storageShutdownTimeout
        );
        trainingTransactions = new TrainingTransactionService(
                new TrainingTransactionJournal(transactionJournalPath),
                storageShutdownTimeout
        );

        trainingCoordinator = new TrainingTransactionCoordinator(this, profiles, trainingTransactions);
        SkillRegistry skills = new SkillRegistry();
        SkillScrollFactory scrolls = new SkillScrollFactory(this);
        MentorListener mentors = new MentorListener(this, profiles, skills, trainingCoordinator);
        combat = new SkillCombatService(this, profiles);
        SkillScrollListener scrollListener = new SkillScrollListener(
                this, profiles, skills, scrolls, trainingCoordinator);
        WeaponMasteryListener masteryListener = new WeaponMasteryListener(this, profiles);
        ProfileListener profileListener = new ProfileListener(this, profiles);

        MenuNavigationTracker menuNavigation = new MenuNavigationTracker();
        ProfileMenuService profileMenus = new ProfileMenuService(this, profiles, menuNavigation);
        SkillMenuService skillMenus = new SkillMenuService(this, profiles, skills, menuNavigation);
        MainMenuService mainMenus = new MainMenuService(profileMenus, skillMenus, menuNavigation);

        getServer().getPluginManager().registerEvents(profileListener, this);
        getServer().getPluginManager().registerEvents(menuNavigation, this);
        getServer().getPluginManager().registerEvents(masteryListener, this);
        getServer().getPluginManager().registerEvents(new ProfileMenuListener(mainMenus), this);
        getServer().getPluginManager().registerEvents(new MainMenuListener(mainMenus), this);
        getServer().getPluginManager().registerEvents(new SkillMenuListener(mainMenus, skills, skillMenus), this);
        getServer().getPluginManager().registerEvents(mentors, this);
        getServer().getPluginManager().registerEvents(trainingCoordinator, this);
        // A plugin reload can leave players online; recover them as well as
        // handling subsequent PlayerJoinEvent callbacks.
        for (org.bukkit.entity.Player onlinePlayer : getServer().getOnlinePlayers()) {
            profileListener.load(onlinePlayer);
            masteryListener.load(onlinePlayer);
            trainingCoordinator.recover(onlinePlayer);
        }
        getServer().getPluginManager().registerEvents(combat, this);
        getServer().getPluginManager().registerEvents(scrollListener, this);

        TherianCommand handler = new TherianCommand(this, profiles, skills, combat, mentors, scrolls,
                profileMenus, mainMenus, skillMenus, trainingTransactions);
        command.setExecutor(handler);
        command.setTabCompleter(handler);

        getLogger().info("THERIAN Core " + getPluginMeta().getVersion() + " загружен.");
    }

    @Override
    public void onDisable() {
        if (combat != null) {
            try {
                combat.shutdown();
            } catch (RuntimeException exception) {
                getLogger().log(Level.SEVERE, "Очистка боевой подсистемы завершилась с ошибками.", exception);
            } finally {
                combat = null;
            }
        }
        // Drain profile operations first: their completion callbacks may still
        // need to persist the final training transaction state in the journal.
        if (profiles != null) {
            try {
                profiles.close();
                getLogger().info("Хранилище профилей THERIAN остановлено.");
            } catch (RuntimeException exception) {
                getLogger().log(Level.SEVERE, "Остановка хранилища профилей завершилась с ошибками.", exception);
            } finally {
                profiles = null;
            }
        }
        if (trainingTransactions != null) {
            try {
                trainingTransactions.close();
                getLogger().info("Журнал транзакций обучения остановлен.");
            } catch (RuntimeException exception) {
                getLogger().log(Level.SEVERE, "Остановка журнала транзакций обучения завершилась с ошибками.", exception);
            } finally {
                trainingTransactions = null;
            }
        }
        getLogger().info("THERIAN Core остановлен.");
    }
}
