package net.therian.core.storage;

import java.io.IOException;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.channels.OverlappingFileLockException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentMap;
import java.util.concurrent.locks.ReentrantLock;

/**
 * Coordinates access to one plugin-owned storage directory across service
 * instances, including separate plugin class loaders and processes.
 */
public final class StoragePathLocks {
    private static final ConcurrentMap<Path, ReentrantLock> JVM_LOCKS = new ConcurrentHashMap<>();
    private static final long RETRY_DELAY_MILLIS = 10L;

    private StoragePathLocks() {
    }

    public static Guard acquire(Path directory) throws IOException {
        if (directory == null) throw new IllegalArgumentException("directory cannot be null");
        Path requested = directory.toAbsolutePath().normalize();
        Path parent = requested.getParent();
        if (parent == null || requested.getFileName() == null) {
            throw new IOException("Storage path must have a parent directory: " + requested);
        }

        // Create the stable lock-file parent before choosing the lock identity.
        // Otherwise the nearest-existing-ancestor strategy changes locations
        // after the storage directory is first created, splitting the lock.
        Files.createDirectories(parent);
        Path realParent = parent.toRealPath();
        if (!Files.isDirectory(realParent, LinkOption.NOFOLLOW_LINKS)
                || Files.isSymbolicLink(realParent)) {
            throw new IOException("Storage lock parent must be a real directory: " + realParent);
        }
        Path key = realParent.resolve(requested.getFileName()).normalize();
        ReentrantLock jvmLock = JVM_LOCKS.computeIfAbsent(key, ignored -> new ReentrantLock());
        jvmLock.lock();

        FileChannel channel = null;
        try {
            Path lockFile = lockFileFor(key);
            channel = FileChannel.open(lockFile,
                    StandardOpenOption.CREATE, StandardOpenOption.WRITE, LinkOption.NOFOLLOW_LINKS);
            FileLock fileLock = acquireFileLock(channel);
            return new Guard(jvmLock, channel, fileLock);
        } catch (IOException | RuntimeException exception) {
            if (channel != null) {
                try {
                    channel.close();
                } catch (IOException closeError) {
                    exception.addSuppressed(closeError);
                }
            }
            jvmLock.unlock();
            throw exception;
        }
    }

    private static Path lockFileFor(Path directory) throws IOException {
        Path anchor = directory.getParent();
        if (anchor == null || !Files.isDirectory(anchor, LinkOption.NOFOLLOW_LINKS)
                || Files.isSymbolicLink(anchor)) {
            throw new IOException("Storage lock parent is not a safe directory: " + anchor);
        }

        String digest;
        try {
            byte[] hash = MessageDigest.getInstance("SHA-256")
                    .digest(directory.toString().getBytes(StandardCharsets.UTF_8));
            digest = HexFormat.of().formatHex(hash);
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 is unavailable", exception);
        }
        return anchor.resolve(".therian-storage-" + digest + ".lock");
    }

    private static FileLock acquireFileLock(FileChannel channel) throws IOException {
        while (true) {
            try {
                FileLock lock = channel.tryLock();
                if (lock != null) return lock;
            } catch (OverlappingFileLockException ignored) {
                // Another THERIAN class loader in this JVM owns the same lock file.
            }

            try {
                Thread.sleep(RETRY_DELAY_MILLIS);
            } catch (InterruptedException exception) {
                Thread.currentThread().interrupt();
                throw new IOException("Interrupted while waiting for storage path lock", exception);
            }
        }
    }

    public static final class Guard implements AutoCloseable {
        private final ReentrantLock jvmLock;
        private final FileChannel channel;
        private final FileLock fileLock;
        private boolean closed;

        private Guard(ReentrantLock jvmLock, FileChannel channel, FileLock fileLock) {
            this.jvmLock = jvmLock;
            this.channel = channel;
            this.fileLock = fileLock;
        }

        @Override
        public void close() throws IOException {
            if (closed) return;
            closed = true;
            IOException failure = null;
            try {
                fileLock.release();
            } catch (IOException exception) {
                failure = exception;
            }
            try {
                channel.close();
            } catch (IOException exception) {
                if (failure == null) failure = exception;
                else failure.addSuppressed(exception);
            } finally {
                jvmLock.unlock();
            }
            if (failure != null) throw failure;
        }
    }
}
