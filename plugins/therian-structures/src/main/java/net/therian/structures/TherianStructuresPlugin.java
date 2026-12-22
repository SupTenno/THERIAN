package net.therian.structures;

import org.bukkit.plugin.java.JavaPlugin;

import java.io.File;
import java.nio.file.Files;
import java.nio.file.LinkOption;

public final class TherianStructuresPlugin extends JavaPlugin {
    private File schematicsDirectory;
    private File plansDirectory;
    private SettlementBuildService settlementBuildService;

    @Override
    public void onEnable() {
        if (!ensureDirectory(getDataFolder())) {
            getLogger().severe("Plugin data folder must be a regular non-symlink directory.");
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        schematicsDirectory = new File(getDataFolder(), "schematics");
        plansDirectory = new File(getDataFolder(), "plans");
        if (!ensureDirectory(schematicsDirectory) || !ensureDirectory(plansDirectory)) {
            getLogger().severe("Could not create THERIANStructures data directories.");
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        if (getCommand("therianstructures") == null) {
            getLogger().severe("Command therianstructures is missing from plugin.yml");
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        settlementBuildService = new SettlementBuildService(this);
        getCommand("therianstructures").setExecutor(new StructuresCommand(this));
        getLogger().info("Loaded THERIAN structure service. Schematics directory: "
                + schematicsDirectory.getAbsolutePath() + ", plans directory: " + plansDirectory.getAbsolutePath());
    }

    private boolean ensureDirectory(File directory) {
        var path = directory.toPath();
        if (Files.isSymbolicLink(path)) return false;
        if (Files.isDirectory(path, LinkOption.NOFOLLOW_LINKS)) return true;
        if (Files.exists(path, LinkOption.NOFOLLOW_LINKS)) return false;
        return directory.mkdirs() && Files.isDirectory(path, LinkOption.NOFOLLOW_LINKS);
    }

    File getSchematicsDirectory() { return schematicsDirectory; }
    File getPlansDirectory() { return plansDirectory; }
    SettlementBuildService getSettlementBuildService() { return settlementBuildService; }
}
