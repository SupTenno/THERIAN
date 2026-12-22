package net.therian.core.storage;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

/** Shared path validation for server-owned catalogues and profile storage. */
public final class PathSafety {
    private PathSafety() {
    }

    /**
     * Rejects symbolic links in every existing component of an absolute path,
     * including ancestors of the configured data directory.
     */
    public static void rejectSymbolicLinks(Path path) throws IOException {
        if (path == null) {
            throw new IllegalArgumentException("Path cannot be null");
        }
        Path absolute = path.toAbsolutePath().normalize();
        Path cursor = absolute.getRoot();
        if (cursor == null) {
            throw new IOException("Path must have a filesystem root: " + absolute);
        }
        for (Path segment : absolute) {
            cursor = cursor.resolve(segment);
            if (Files.isSymbolicLink(cursor)) {
                throw new IOException("Symbolic links are not allowed in THERIAN data paths: " + cursor);
            }
        }
    }
}
