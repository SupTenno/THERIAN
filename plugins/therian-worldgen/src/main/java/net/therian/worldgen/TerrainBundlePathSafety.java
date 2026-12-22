package net.therian.worldgen;

import java.io.IOException;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.Objects;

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
    /**
     * Creates one missing directory below an existing, non-symlink parent.
     * The parent is never recursively created: the server world container must
     * already exist. A concurrent creator is accepted only if it created a
     * real directory at the requested path.
     */
    static void createDirectChildDirectory(Path directory) throws IOException {
        if (directory == null) {
            throw new IOException("World directory cannot be null");
        }
        rejectSymbolicLinks(directory);
        Path absolute = directory.toAbsolutePath().normalize();
        Path parent = absolute.getParent();
        if (parent == null) {
            throw new IOException("World directory must have an existing parent");
        }
        rejectSymbolicLinks(parent);
        BasicFileAttributes parentBefore = readDirectoryAttributes(parent, "World container");

        if (!Files.exists(absolute, LinkOption.NOFOLLOW_LINKS)) {
            try {
                Files.createDirectory(absolute);
            } catch (FileAlreadyExistsException concurrentCreation) {
                // Validate the winner below; never follow its path blindly.
            }
        }

        rejectSymbolicLinks(absolute);
        readDirectoryAttributes(absolute, "World folder");
        BasicFileAttributes parentAfter = readDirectoryAttributes(parent, "World container");
        Object beforeKey = parentBefore.fileKey();
        Object afterKey = parentAfter.fileKey();
        boolean sameParent = beforeKey != null || afterKey != null
                ? Objects.equals(beforeKey, afterKey)
                : parentBefore.creationTime().equals(parentAfter.creationTime());
        if (!sameParent) {
            throw new IOException("World container was replaced while creating the world folder");
        }
    }

    private static BasicFileAttributes readDirectoryAttributes(Path path, String label) throws IOException {
        BasicFileAttributes attributes = Files.readAttributes(
                path, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
        if (!attributes.isDirectory() || attributes.isSymbolicLink()) {
            throw new IOException(label + " must be an existing non-symlink directory: " + path);
        }
        return attributes;
    }

}
