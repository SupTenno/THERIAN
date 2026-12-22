package net.therian.core.skills;

import java.time.Duration;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.Callable;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.TimeUnit;

/**
 * Asynchronous boundary for the file-backed training journal.
 *
 * Every public operation is serialized on one worker. Methods never accept
 * Bukkit objects and must be called with immutable transaction data only.
 */
public final class TrainingTransactionService implements AutoCloseable {
    private final TrainingTransactionJournal journal;
    private final ExecutorService executor;
    private final Duration shutdownTimeout;
    private final Object lifecycleLock = new Object();
    private boolean closing;

    public TrainingTransactionService(TrainingTransactionJournal journal) {
        this(journal, Duration.ofSeconds(30));
    }

    public TrainingTransactionService(TrainingTransactionJournal journal, Duration shutdownTimeout) {
        if (journal == null) throw new IllegalArgumentException("journal cannot be null");
        if (shutdownTimeout == null || shutdownTimeout.isNegative() || shutdownTimeout.isZero()) {
            throw new IllegalArgumentException("shutdownTimeout must be positive");
        }
        try {
            shutdownTimeout.toNanos();
        } catch (ArithmeticException exception) {
            throw new IllegalArgumentException("shutdownTimeout is too large", exception);
        }
        this.journal = journal;
        this.shutdownTimeout = shutdownTimeout;
        this.executor = Executors.newSingleThreadExecutor(task -> {
            Thread thread = new Thread(task, "THERIAN-Training-Journal");
            thread.setDaemon(true);
            return thread;
        });
    }

    public CompletableFuture<Void> create(TrainingTransactionRecord record) {
        return submit(() -> {
            journal.create(record);
            return null;
        });
    }

    public CompletableFuture<Void> update(TrainingTransactionRecord record) {
        return submit(() -> {
            journal.update(record);
            return null;
        });
    }

    public CompletableFuture<Optional<TrainingTransactionRecord>> load(UUID playerId, UUID transactionId) {
        return submit(() -> journal.load(playerId, transactionId));
    }

    public CompletableFuture<List<TrainingTransactionRecord>> findUnresolved(UUID playerId) {
        return submit(() -> journal.findUnresolved(playerId));
    }

    private <T> CompletableFuture<T> submit(Callable<T> operation) {
        CompletableFuture<T> future = new CompletableFuture<>();
        PendingTask<T> task = new PendingTask<>(operation, future);
        synchronized (lifecycleLock) {
            if (closing) {
                future.completeExceptionally(
                        new IllegalStateException("Training transaction service is shutting down"));
                return future;
            }
            try {
                executor.execute(task);
            } catch (RejectedExecutionException exception) {
                future.completeExceptionally(exception);
            }
        }
        return future;
    }

    /**
     * Stops accepting operations and waits for every accepted journal task.
     * If the timeout expires, queued tasks are completed exceptionally rather
     * than being silently removed with permanently incomplete futures.
     */
    @Override
    public void close() {
        synchronized (lifecycleLock) {
            closing = true;
            executor.shutdown();
        }
        try {
            if (!executor.awaitTermination(shutdownTimeout.toNanos(), TimeUnit.NANOSECONDS)) {
                rejectQueued(executor.shutdownNow(),
                        new RejectedExecutionException("Training journal shutdown timed out"));
                throw new IllegalStateException("Training journal executor did not stop before timeout");
            }
        } catch (InterruptedException exception) {
            rejectQueued(executor.shutdownNow(),
                    new RejectedExecutionException("Training journal shutdown was interrupted", exception));
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Interrupted while stopping training journal executor", exception);
        }
    }

    private static void rejectQueued(List<Runnable> tasks, RejectedExecutionException reason) {
        for (Runnable task : tasks) {
            if (task instanceof PendingTask<?> pending) {
                pending.reject(reason);
            }
        }
    }

    private static final class PendingTask<T> implements Runnable {
        private final Callable<T> operation;
        private final CompletableFuture<T> future;

        private PendingTask(Callable<T> operation, CompletableFuture<T> future) {
            this.operation = operation;
            this.future = future;
        }

        @Override
        public void run() {
            if (future.isDone()) return;
            try {
                future.complete(operation.call());
            } catch (Throwable exception) {
                future.completeExceptionally(exception);
            }
        }

        private void reject(RejectedExecutionException exception) {
            future.completeExceptionally(exception);
        }
    }
}
