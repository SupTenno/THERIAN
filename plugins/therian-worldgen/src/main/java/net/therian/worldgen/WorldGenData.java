package net.therian.worldgen;

import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.nio.channels.Channels;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.security.DigestInputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;

final class WorldGenData {
    static final byte FLAG_LAND = 1;
    static final byte FLAG_WATER = 2;
    static final byte FLAG_RIVER = 4;
    static final byte FLAG_LAKE = 8;
    static final byte FLAG_TREE = 16;
    static final short NO_WATER = Short.MIN_VALUE;
    private static final byte[] MAGIC = "THERIAN1".getBytes(java.nio.charset.StandardCharsets.US_ASCII);
    private static final int MAX_CELLS = 16_000_000;

    private final int width;
    private final int height;
    private final int seaLevel;
    private final int minY;
    private final int maxY;
    private final int originX;
    private final int originZ;
    private final int spawnX;
    private final int spawnZ;
    private final short[] ground;
    private final short[] water;
    private final byte[] biome;
    private final byte[] flags;
    private final byte[] treeSpecies;
    private final int oceanSample;
    private final int riverSample;
    private final int lakeSample;

    private WorldGenData(int width, int height, int seaLevel, int minY, int maxY,
                         int originX, int originZ, int spawnX, int spawnZ,
                         short[] ground, short[] water, byte[] biome, byte[] flags,
                         byte[] treeSpecies) {
        this.width = width;
        this.height = height;
        this.seaLevel = seaLevel;
        this.minY = minY;
        this.maxY = maxY;
        this.originX = originX;
        this.originZ = originZ;
        this.spawnX = spawnX;
        this.spawnZ = spawnZ;
        this.ground = ground;
        this.water = water;
        this.biome = biome;
        this.flags = flags;
        this.treeSpecies = treeSpecies;
        this.oceanSample = findSample((byte) (FLAG_WATER), (byte) (FLAG_LAND));
        this.riverSample = findSample(FLAG_RIVER, (byte) 0);
        this.lakeSample = findSample(FLAG_LAKE, (byte) 0);
    }

    static WorldGenData load(Path path) throws IOException {
        return load(path, null);
    }

    static WorldGenData load(Path path, byte[] expectedSha256) throws IOException {
        TerrainBundlePathSafety.rejectSymbolicLinks(path);
        if (!Files.isRegularFile(path, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Terrain bundle must be a regular non-symlink file");
        }
        if (expectedSha256 != null && expectedSha256.length != 32) {
            throw new IOException("Expected terrain bundle SHA-256 must contain exactly 32 bytes");
        }

        MessageDigest digest = null;
        if (expectedSha256 != null) {
            try {
                digest = MessageDigest.getInstance("SHA-256");
            } catch (NoSuchAlgorithmException exception) {
                throw new IOException("SHA-256 is unavailable in this Java runtime", exception);
            }
        }

        try (FileChannel channel = FileChannel.open(
                path, StandardOpenOption.READ, LinkOption.NOFOLLOW_LINKS)) {
            long openedFileSize = channel.size();
            var fileInput = Channels.newInputStream(channel);
            var bufferedInput = new BufferedInputStream(fileInput);
            var checkedInput = digest == null ? bufferedInput : new DigestInputStream(bufferedInput, digest);
            DataInputStream input = new DataInputStream(checkedInput);
            byte[] magic = input.readNBytes(MAGIC.length);
            if (!Arrays.equals(magic, MAGIC)) {
                throw new IOException("Invalid THERIAN terrain bundle signature");
            }
            int width = input.readInt();
            int height = input.readInt();
            int seaLevel = input.readInt();
            int minY = input.readInt();
            int maxY = input.readInt();
            int originX = input.readInt();
            int originZ = input.readInt();
            int spawnX = input.readInt();
            int spawnZ = input.readInt();
            long cellCount = (long) width * height;
            if (width < 16 || height < 16 || cellCount > MAX_CELLS) {
                throw new IOException("Invalid terrain bundle dimensions: " + width + "x" + height);
            }
            if (minY >= seaLevel || seaLevel >= maxY || (long) maxY - minY > 1024L) {
                throw new IOException("Invalid terrain bundle vertical range");
            }
            long lastWorldX = (long) originX + width - 1L;
            long lastWorldZ = (long) originZ + height - 1L;
            if (lastWorldX > Integer.MAX_VALUE || lastWorldX < Integer.MIN_VALUE
                    || lastWorldZ > Integer.MAX_VALUE || lastWorldZ < Integer.MIN_VALUE) {
                throw new IOException("Terrain raster world coordinates exceed the supported integer range");
            }
            if (spawnX < 0 || spawnZ < 0 || spawnX >= width || spawnZ >= height) {
                throw new IOException("Spawn candidate is outside the terrain raster");
            }

            long expectedFileSize = 44L + cellCount * 8L;
            if (openedFileSize != expectedFileSize || channel.size() != expectedFileSize) {
                throw new IOException("Terrain bundle size does not match its header dimensions");
            }

            int size = (int) cellCount;
            short[] ground = new short[size];
            short[] water = new short[size];
            byte[] biome = new byte[size];
            byte[] flags = new byte[size];
            byte[] species = new byte[size];
            for (int i = 0; i < size; i++) {
                ground[i] = input.readShort();
                water[i] = input.readShort();
                biome[i] = input.readByte();
                flags[i] = input.readByte();
                species[i] = input.readByte();
                input.readByte(); // reserved for compatible future formats
                int mask = Byte.toUnsignedInt(flags[i]);
                if ((mask & ~31) != 0) {
                    throw new IOException("Unknown cell flags at cell " + i);
                }
                boolean hasLand = (mask & FLAG_LAND) != 0;
                boolean hasWater = (mask & FLAG_WATER) != 0;
                if (!hasLand && Byte.toUnsignedInt(biome[i]) != 0) {
                    throw new IOException("Ocean cell must use biome code 0 at cell " + i);
                }
                if (!hasLand && !hasWater) {
                    throw new IOException("Cell has neither land nor water classification at cell " + i);
                }
                if (hasWater != (water[i] != NO_WATER)) {
                    throw new IOException("Water flag/surface mismatch at cell " + i);
                }
                boolean hasTree = (mask & FLAG_TREE) != 0;
                boolean hasTreeSpecies = Byte.toUnsignedInt(species[i]) != 0;
                if (hasTree != hasTreeSpecies) {
                    throw new IOException("Tree flag/species mismatch at cell " + i);
                }
                if (hasTree && (!hasLand || hasWater)) {
                    throw new IOException("Tree candidate must be dry land at cell " + i);
                }
                if ((mask & (FLAG_RIVER | FLAG_LAKE)) == (FLAG_RIVER | FLAG_LAKE)) {
                    throw new IOException("Cell cannot be both river and lake at cell " + i);
                }
                if ((mask & (FLAG_RIVER | FLAG_LAKE)) != 0 && (!hasLand || !hasWater)) {
                    throw new IOException("Freshwater feature must be water on land at cell " + i);
                }
                if (Byte.toUnsignedInt(biome[i]) > 8 || Byte.toUnsignedInt(species[i]) > 3) {
                    throw new IOException("Unknown biome or tree code at cell " + i);
                }
                long groundY = (long) seaLevel + ground[i];
                if (groundY <= minY || groundY >= (long) maxY - 1L) {
                    throw new IOException("Ground outside world height at cell " + i);
                }
                if (hasWater) {
                    long waterY = (long) seaLevel + water[i];
                    if (waterY <= groundY || waterY >= maxY) {
                        throw new IOException("Invalid water column at cell " + i);
                    }
                }
            }
            for (int x = 0; x < width; x++) {
                if (!isOceanBorderCell(flags[x]) || !isOceanBorderCell(flags[(height - 1) * width + x])) {
                    throw new IOException("Terrain raster must have an ocean border on every edge");
                }
            }
            for (int z = 0; z < height; z++) {
                if (!isOceanBorderCell(flags[z * width]) || !isOceanBorderCell(flags[z * width + width - 1])) {
                    throw new IOException("Terrain raster must have an ocean border on every edge");
                }
            }
            if (input.read() != -1) {
                throw new IOException("Terrain bundle contains unexpected trailing data");
            }
            if (channel.size() != expectedFileSize) {
                throw new IOException("Terrain bundle changed size while it was being read");
            }
            if (expectedSha256 != null && !MessageDigest.isEqual(expectedSha256, digest.digest())) {
                throw new IOException("Terrain bundle SHA-256 does not match its sidecar");
            }
            int spawnIndex = spawnZ * width + spawnX;
            int spawnFlags = Byte.toUnsignedInt(flags[spawnIndex]);
            if ((spawnFlags & FLAG_LAND) == 0 || (spawnFlags & (FLAG_WATER | FLAG_TREE)) != 0) {
                throw new IOException("Spawn candidate is not dry, tree-free land");
            }
            return new WorldGenData(width, height, seaLevel, minY, maxY, originX, originZ,
                    spawnX, spawnZ, ground, water, biome, flags, species);
        }
    }

    private static boolean isOceanBorderCell(byte rawFlags) {
        int mask = Byte.toUnsignedInt(rawFlags);
        return (mask & FLAG_WATER) != 0 && (mask & (FLAG_LAND | FLAG_RIVER | FLAG_LAKE | FLAG_TREE)) == 0;
    }

    private int findSample(byte required, byte forbidden) {
        for (int i = 0; i < flags.length; i++) {
            int value = Byte.toUnsignedInt(flags[i]);
            if ((value & Byte.toUnsignedInt(required)) == Byte.toUnsignedInt(required)
                    && (value & Byte.toUnsignedInt(forbidden)) == 0) {
                return i;
            }
        }
        return -1;
    }

    private int index(int worldX, int worldZ) {
        long x = (long) worldX - originX;
        long z = (long) worldZ - originZ;
        return x < 0 || z < 0 || x >= width || z >= height
                ? -1 : (int) (z * width + x);
    }

    int groundAt(int x, int z) {
        int i = index(x, z);
        if (i >= 0) return ground[i];
        int localX = (int) Math.max(0L, Math.min(width - 1L, (long) x - originX));
        int localZ = (int) Math.max(0L, Math.min(height - 1L, (long) z - originZ));
        return ground[localZ * width + localX];
    }
    int waterAt(int x, int z) { int i = index(x, z); return i < 0 ? 0 : water[i]; }
    int biomeAt(int x, int z) { int i = index(x, z); return i < 0 ? 0 : Byte.toUnsignedInt(biome[i]); }
    int flagsAt(int x, int z) { int i = index(x, z); return i < 0 ? FLAG_WATER : Byte.toUnsignedInt(flags[i]); }
    int treeSpeciesAt(int x, int z) { int i = index(x, z); return i < 0 ? 0 : Byte.toUnsignedInt(treeSpecies[i]); }
    boolean inside(int x, int z) { return index(x, z) >= 0; }
    int worldSpawnX() { return originX + spawnX; }
    int worldSpawnZ() { return originZ + spawnZ; }
    int spawnGroundY() { return seaLevel + ground[spawnZ * width + spawnX]; }
    int seaLevel() { return seaLevel; }
    int minY() { return minY; }
    int maxY() { return maxY; }
    int width() { return width; }
    int height() { return height; }
    int originX() { return originX; }
    int originZ() { return originZ; }
    int oceanSample() { return oceanSample; }
    int riverSample() { return riverSample; }
    int lakeSample() { return lakeSample; }
    int sampleX(int index) { return index < 0 ? Integer.MIN_VALUE : originX + index % width; }
    int sampleZ(int index) { return index < 0 ? Integer.MIN_VALUE : originZ + index / width; }
}
