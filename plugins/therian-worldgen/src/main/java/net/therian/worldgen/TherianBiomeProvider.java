package net.therian.worldgen;

import org.bukkit.block.Biome;
import org.bukkit.generator.BiomeProvider;
import org.bukkit.generator.WorldInfo;

import java.util.List;

final class TherianBiomeProvider extends BiomeProvider {
    private static final Biome[] BY_CODE = {
            Biome.OCEAN, Biome.TAIGA, Biome.WINDSWEPT_HILLS, Biome.FOREST,
            Biome.PLAINS, Biome.BIRCH_FOREST, Biome.WINDSWEPT_HILLS,
            Biome.BEACH, Biome.RIVER
    };
    private static final List<Biome> USED_BIOMES = List.of(
            Biome.OCEAN, Biome.TAIGA, Biome.WINDSWEPT_HILLS, Biome.FOREST,
            Biome.PLAINS, Biome.BIRCH_FOREST, Biome.BEACH, Biome.RIVER
    );

    private final WorldGenData data;

    TherianBiomeProvider(WorldGenData data) {
        this.data = data;
    }

    @Override
    public Biome getBiome(WorldInfo worldInfo, int x, int y, int z) {
        return biomeForCode(data.biomeAt(x, z));
    }

    static Biome biomeForCode(int code) {
        return BY_CODE[code >= 0 && code < BY_CODE.length ? code : 0];
    }

    @Override
    public List<Biome> getBiomes(WorldInfo worldInfo) {
        return USED_BIOMES;
    }
}
