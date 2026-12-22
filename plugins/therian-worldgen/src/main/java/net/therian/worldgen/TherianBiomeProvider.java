package net.therian.worldgen;

import org.bukkit.block.Biome;
import org.bukkit.generator.BiomeProvider;
import org.bukkit.generator.WorldInfo;

import java.util.List;

final class TherianBiomeProvider extends BiomeProvider {
    private static final List<Biome> BIOMES = List.of(
            Biome.OCEAN,
            Biome.TAIGA,
            Biome.WINDSWEPT_HILLS,
            Biome.FOREST,
            Biome.PLAINS,
            Biome.BIRCH_FOREST,
            Biome.WINDSWEPT_HILLS,
            Biome.BEACH,
            Biome.RIVER
    );

    private final WorldGenData data;

    TherianBiomeProvider(WorldGenData data) {
        this.data = data;
    }

    @Override
    public Biome getBiome(WorldInfo worldInfo, int x, int y, int z) {
        int code = data.biomeAt(x, z);
        return BIOMES.get(code >= 0 && code < BIOMES.size() ? code : 0);
    }

    @Override
    public List<Biome> getBiomes(WorldInfo worldInfo) {
        return BIOMES;
    }
}
