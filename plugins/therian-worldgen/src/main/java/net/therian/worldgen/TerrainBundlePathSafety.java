package net.therian.worldgen;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

/** Rejects symlinks in every existing component of a WorldGen-owned path. */
final class TerrainBundlePathSafety {
    private TerrainBundlePathSafety() {}

    static void rejectSymbolicLinks(Path path) throws IOException {
        if (path == null) {
            throw new IllegalArgumentException("Path cannot be null");
        }
        Path absolute = path.toAbsolutePath();
        for (Path segment : absolute) {
            if ("..".equals(segment.toString())) {
                throw new IOException("Parent traversal is not allowed in WorldGen paths: " + path);
            }
        }
        absolute = absolute.normalize();
        Path cursor = absolute.getRoot();
        if (cursor == null) {
            throw new IOException("WorldGen path must have a filesystem root: " + absolute);
        }
        for (Path segment : absolute) {
            cursor = cursor.resolve(segment);
            if (Files.isSymbolicLink(cursor)) {
                throw new IOException("Symbolic links are not allowed in WorldGen paths: " + cursor);
            }
        }
    }
}
