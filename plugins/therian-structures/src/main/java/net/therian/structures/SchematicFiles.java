package net.therian.structures;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.LinkOption;

final class SchematicFiles {

    private SchematicFiles() {}

    static File resolve(File directory, File candidate) throws IOException {
        if (Files.isSymbolicLink(candidate.toPath())) {
            throw new IOException("symbolic links are not supported");
        }

        File canonicalDirectory = directory.getCanonicalFile();
        File canonicalFile = candidate.getCanonicalFile();
        if (!canonicalFile.getParentFile().equals(canonicalDirectory) || !canonicalFile.isFile()) {
            throw new IOException("file must be a regular file directly inside the schematic directory");
        }
        return canonicalFile;
    }

    static InputStream open(File file) throws IOException {
        return Files.newInputStream(file.toPath(), LinkOption.NOFOLLOW_LINKS);
    }
}
