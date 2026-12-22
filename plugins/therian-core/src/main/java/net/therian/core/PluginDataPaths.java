package net.therian.core;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;

/**
 * Resolves plugin-owned directories without allowing configured paths to escape
 * the plugin data folder through traversal or pre-existing symbolic links.
 */
public final class PluginDataPaths {
    private PluginDataPaths() {
    }

    public static Path resolveDirectory(Path dataDirectory, String relativePath) throws IOException {
        if (dataDirectory == null || relativePath == null || relativePath.isBlank()) {
            throw new IllegalArgumentException("dataDirectory and relativePath are required");
        }

        Path configured = Path.of(relativePath);
        if (configured.isAbsolute()) {
            throw new IllegalArgumentException("Plugin data directory must be relative");
        }

        Path root = dataDirectory.toAbsolutePath().normalize().toRealPath();
        if (!Files.isDirectory(root, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Plugin data folder is not a directory: " + root);
        }

        Path resolved = root.resolve(configured).normalize();
        if (!resolved.startsWith(root)) {
            throw new IllegalArgumentException("Plugin data directory must stay inside the plugin data folder");
        }

        Path current = root;
        for (Path segment : root.relativize(resolved)) {
            current = current.resolve(segment);
            if (Files.notExists(current, LinkOption.NOFOLLOW_LINKS)) {
                break;
            }
            if (Files.isSymbolicLink(current)) {
                throw new IOException("Plugin data path must not contain symbolic links: " + current);
            }
            if (!Files.isDirectory(current, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("Plugin data path component is not a directory: " + current);
            }
        }
        return resolved;
    }
}
