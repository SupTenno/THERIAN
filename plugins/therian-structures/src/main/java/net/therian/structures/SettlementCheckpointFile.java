package net.therian.structures;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.SeekableByteChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.LinkOption;
import java.nio.file.OpenOption;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.Set;
import java.util.UUID;

/** Writes settlement checkpoints without following attacker-controlled temporary symlinks. */
final class SettlementCheckpointFile {
    private SettlementCheckpointFile() {}

    static void writeAtomically(Path target, String content) throws IOException {
        Path normalizedTarget = target.toAbsolutePath().normalize();
        Path parent = normalizedTarget.getParent();
        if (parent == null) {
            throw new IOException("Checkpoint target must have a parent directory.");
        }
        Files.createDirectories(parent);
        if (Files.isSymbolicLink(normalizedTarget)) {
            throw new IOException("Refusing to replace a symbolic-link checkpoint.");
        }

        Path temporary = parent.resolve(
                "." + normalizedTarget.getFileName() + "." + UUID.randomUUID() + ".tmp");
        Set<OpenOption> options = Set.of(
                StandardOpenOption.CREATE_NEW,
                StandardOpenOption.WRITE,
                LinkOption.NOFOLLOW_LINKS
        );
        boolean created = false;
        try {
            try (SeekableByteChannel channel = Files.newByteChannel(temporary, options)) {
                created = true;
                ByteBuffer buffer = StandardCharsets.UTF_8.encode(content);
                while (buffer.hasRemaining()) {
                    channel.write(buffer);
                }
            }

            if (Files.isSymbolicLink(temporary)
                    || !Files.isRegularFile(temporary, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("Temporary checkpoint changed to an unsafe file during save.");
            }
            if (Files.isSymbolicLink(normalizedTarget)) {
                throw new IOException("Checkpoint target became a symbolic link during save.");
            }
            try {
                Files.move(temporary, normalizedTarget,
                        StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            } catch (AtomicMoveNotSupportedException | FileAlreadyExistsException exception) {
                if (Files.isSymbolicLink(normalizedTarget)) {
                    throw new IOException("Refusing to replace a symbolic-link checkpoint.", exception);
                }
                Files.move(temporary, normalizedTarget, StandardCopyOption.REPLACE_EXISTING);
            }
        } finally {
            if (created) {
                Files.deleteIfExists(temporary);
            }
        }
    }
}
