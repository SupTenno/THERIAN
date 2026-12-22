package net.therian.core.skills;

import java.time.Duration;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.Callable;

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

    public CompletableFuture<Optional<TrainingTransactionRecord>> load(UUID transactionId) {
        return submit(() -> journal.load(transactionId));
    }

    public CompletableFuture<List<TrainingTransactionRecord>> findUnresolved(UUID playerId) {
        return submit(() -> journal.findUnresolved(playerId));
    }

    private <T> CompletableFuture<T> submit(Callable<T> operation) {
        synchronized (lifecycleLock) {
            if (closing) return failed(new IllegalStateException("Training transaction service is shutting down"));
            try {
                return CompletableFuture.supplyAsync(() -> {
                    try {
                        return operation.call();
                    } catch (Exception exception) {
                        throw new java.util.concurrent.CompletionException(exception);
                    }
                }, executor);
            } catch (RejectedExecutionException exception) {
                return failed(exception);
            }
        }
    }

    private static <T> CompletableFuture<T> failed(Throwable exception) {
        CompletableFuture<T> future = new CompletableFuture<>();
        future.completeExceptionally(exception);
        return future;
    }

    /**
     * Stops accepting operations and waits for every accepted journal task.
     * On timeout, queued tasks are cancelled and the failure is surfaced.
     */
    @Override
    public void close() {
        synchronized (lifecycleLock) {
            closing = true;
            executor.shutdown();
        }
        try {
            if (!executor.awaitTermination(shutdownTimeout.toNanos(), TimeUnit.NANOSECONDS)) {
                executor.shutdownNow();
                throw new IllegalStateException("Training journal executor did not stop before timeout");
            }
        } catch (InterruptedException exception) {
            executor.shutdownNow();
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Interrupted while stopping training journal executor", exception);
        }
    }
}
