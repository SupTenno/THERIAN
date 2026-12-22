package net.therian.core.storage;

import java.nio.file.Path;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentMap;
import java.util.concurrent.locks.ReentrantLock;

/**
 * Coordinates access to one plugin-owned storage directory across service
 * instances in this JVM. This protects plugin reloads whose previous worker
 * has not stopped yet; it is not an inter-process file lock.
 */
public final class StoragePathLocks {
    private static final ConcurrentMap<Path, ReentrantLock> LOCKS = new ConcurrentHashMap<>();

    private StoragePathLocks() {
    }

    public static Guard acquire(Path directory) {
        if (directory == null) throw new IllegalArgumentException("directory cannot be null");
        Path key = directory.toAbsolutePath().normalize();
        ReentrantLock lock = LOCKS.computeIfAbsent(key, ignored -> new ReentrantLock());
        lock.lock();
        return new Guard(lock);
    }

    public static final class Guard implements AutoCloseable {
        private final ReentrantLock lock;
        private boolean closed;

        private Guard(ReentrantLock lock) {
            this.lock = lock;
        }

        @Override
        public void close() {
            if (closed) return;
            closed = true;
            lock.unlock();
        }
    }
}
