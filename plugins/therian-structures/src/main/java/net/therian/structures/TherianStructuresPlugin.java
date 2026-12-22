package net.therian.structures;

import org.bukkit.plugin.java.JavaPlugin;
import java.io.File;
import java.io.IOException;

public final class TherianStructuresPlugin extends JavaPlugin {
    private File schematicsDirectory;
    private File plansDirectory;
    private SettlementPlacementService settlementPlacement;

    @Override
    public void onEnable() {
        schematicsDirectory = new File(getDataFolder(), "schematics");
        if (!schematicsDirectory.exists() && !schematicsDirectory.mkdirs()) {
            getLogger().severe("Could not create schematics directory: " + schematicsDirectory);
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        plansDirectory = new File(getDataFolder(), "plans");
        if (!plansDirectory.exists() && !plansDirectory.mkdirs()) {
            getLogger().severe("Could not create settlement plans directory: " + plansDirectory);
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        try {
            settlementPlacement = new SettlementPlacementService(this);
        } catch (IOException exception) {
            getLogger().severe("Could not initialize settlement placement ledger: " + exception.getMessage());
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        if (getCommand("therianstructures") == null) {
            getLogger().severe("Command therianstructures is missing from plugin.yml");
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        getCommand("therianstructures").setExecutor(new StructuresCommand(this));
        getLogger().info("Loaded THERIAN structure service. Schematics directory: " + schematicsDirectory.getAbsolutePath());
    }

    File getSchematicsDirectory() { return schematicsDirectory; }
    File getPlansDirectory() { return plansDirectory; }
    SettlementPlacementService getSettlementPlacement() { return settlementPlacement; }
}
