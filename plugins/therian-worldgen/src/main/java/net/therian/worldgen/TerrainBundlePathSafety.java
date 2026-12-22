package net.therian.worldgen;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

/** Rejects symbolic links in every existing component of a WorldGen-owned path. */
final class TerrainBundlePathSafety {
    private TerrainBundlePathSafety() {}

    static void rejectSymbolicLinks(Path path) throws IOException {
        if (path == null) {
            throw new IllegalArgumentException("Path cannot be null");
        }

        // Do not normalize away "..": a preceding component may itself be a symlink,
        // and checking the original path component-by-component must see it.
        Path absolute = path.toAbsolutePath();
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
