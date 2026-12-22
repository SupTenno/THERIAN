package net.therian.structures;

import org.bukkit.plugin.java.JavaPlugin;
import java.io.File;

public final class TherianStructuresPlugin extends JavaPlugin {
    private File schematicsDirectory;

    @Override
    public void onEnable() {
        schematicsDirectory = new File(getDataFolder(), "schematics");
        if (!schematicsDirectory.exists() && !schematicsDirectory.mkdirs()) {
            getLogger().severe("Could not create schematics directory: " + schematicsDirectory);
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        if (getCommand("therianstructures") == null) {
            getLogger().severe("Command therianstructures is missing from plugin.yml");
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        getCommand("therianstructures").setExecutor(new StructuresCommand(this));
        if (!getServer().getPluginManager().isPluginEnabled("WorldEdit")) {
            getLogger().warning("WorldEdit is not installed. Structure listing works; paste requires WorldEdit 7.4.6+ for Minecraft 1.21.11.");
        }
        getLogger().info("Loaded THERIAN structure service. Schematics directory: " + schematicsDirectory.getAbsolutePath());
    }

    File getSchematicsDirectory() { return schematicsDirectory; }
}
