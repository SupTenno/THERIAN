package net.therian.core.profile;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionException;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

import static org.junit.jupiter.api.Assertions.*;

class ProfileServiceTest {
    @TempDir
    Path directory;

    @Test
    void profileIsPersistedWhenUnloaded() {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        ProfileService service = new ProfileService(storage);
        try {
            PlayerProfile loaded = service.load(playerId, "Adventurer").join();
            assertEquals(1, loaded.level());
            assertEquals(ProfileState.READY, service.state(playerId));

            PlayerProfile updated = service.addExperience(playerId, "Adventurer", 100).join();
            assertEquals(2, updated.level());

            service.unload(playerId).join();
            assertEquals(ProfileState.NOT_LOADED, service.state(playerId));

            ProfileService restoredService = new ProfileService(storage);
            try {
                PlayerProfile restored = restoredService.load(playerId, "Adventurer").join();
                assertEquals(2, restored.level());
                assertEquals(0, restored.experience());
            } finally {
                restoredService.close();
            }
        } finally {
            service.close();
        }
    }

    @Test
    void stateIsLoadingUntilProfileLoadCompletes() throws Exception {
        UUID playerId = UUID.randomUUID();
        CountDownLatch loadStarted = new CountDownLatch(1);
        CountDownLatch allowLoad = new CountDownLatch(1);
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) throws IOException {
                loadStarted.countDown();
                try {
                    if (!allowLoad.await(2, TimeUnit.SECONDS)) {
                        throw new IOException("Timed out waiting for test release");
                    }
                } catch (InterruptedException exception) {
                    Thread.currentThread().interrupt();
                    throw new IOException("Interrupted", exception);
                }
                return PlayerProfile.create(id, name);
            }

            @Override
            public void save(PlayerProfile profile) {
                // No-op test repository.
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            CompletableFuture<PlayerProfile> loading = service.load(playerId, "Adventurer");
            assertTrue(loadStarted.await(2, TimeUnit.SECONDS));
            assertEquals(ProfileState.LOADING, service.state(playerId));

            allowLoad.countDown();
            assertEquals(playerId, loading.join().playerId());
            assertEquals(ProfileState.READY, service.state(playerId));
        } finally {
            allowLoad.countDown();
            service.close();
        }
    }

    @Test
    void failedLoadPublishesFailedState() {
        UUID playerId = UUID.randomUUID();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) throws IOException {
                throw new IOException("Simulated storage failure");
            }

            @Override
            public void save(PlayerProfile profile) {
                fail("save must not be called after a failed load");
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            assertThrows(CompletionException.class,
                    () -> service.load(playerId, "Adventurer").join());
            assertEquals(ProfileState.FAILED, service.state(playerId));
        } finally {
            service.close();
        }
    }

    @Test
    void repeatedLoadDoesNotWriteAnUnchangedCachedProfile() {
        UUID playerId = UUID.randomUUID();
        java.util.concurrent.atomic.AtomicInteger saves = new java.util.concurrent.atomic.AtomicInteger();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) {
                return PlayerProfile.create(id, name);
            }

            @Override
            public void save(PlayerProfile profile) {
                saves.incrementAndGet();
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            PlayerProfile first = service.load(playerId, "Adventurer").join();
            PlayerProfile second = service.load(playerId, "Adventurer").join();

            assertEquals(first, second);
            assertEquals(1, saves.get());
        } finally {
            service.close();
        }
    }

    @Test
    void failedExperienceSaveKeepsCachedProfileReadyForRetry() {
        UUID playerId = UUID.randomUUID();
        java.util.concurrent.atomic.AtomicInteger saves = new java.util.concurrent.atomic.AtomicInteger();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) {
                return PlayerProfile.create(id, name);
            }

            @Override
            public void save(PlayerProfile profile) throws IOException {
                if (saves.incrementAndGet() == 2) {
                    throw new IOException("Simulated write failure");
                }
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(playerId, "Adventurer").join();

            assertThrows(CompletionException.class,
                    () -> service.addExperience(playerId, "Adventurer", 20).join());
            assertEquals(ProfileState.READY, service.state(playerId));

            PlayerProfile retried = service.addExperience(playerId, "Adventurer", 20).join();
            assertEquals(20, retried.experience());
            assertEquals(ProfileState.READY, service.state(playerId));
        } finally {
            service.close();
        }
    }

    @Test
    void failedUnloadKeepsProfileAvailableForRetry() {
        UUID playerId = UUID.randomUUID();
        java.util.concurrent.atomic.AtomicInteger saves = new java.util.concurrent.atomic.AtomicInteger();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) {
                return PlayerProfile.create(id, name);
            }

            @Override
            public void save(PlayerProfile profile) throws IOException {
                if (saves.incrementAndGet() == 2) {
                    throw new IOException("Simulated write failure");
                }
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(playerId, "Adventurer").join();
            assertThrows(CompletionException.class, () -> service.unload(playerId).join());
            assertEquals(ProfileState.READY, service.state(playerId));

            service.unload(playerId).join();
            assertEquals(ProfileState.NOT_LOADED, service.state(playerId));
        } finally {
            service.close();
        }
    }

    @Test
    void closePersistsCachedProfilesAndRejectsNewWork() {
        UUID playerId = UUID.randomUUID();
        ProfileStorage storage = new ProfileStorage(directory);
        ProfileService service = new ProfileService(storage, Duration.ofSeconds(2));

        service.load(playerId, "Adventurer").join();
        service.addExperience(playerId, "Adventurer", 175).join();
        service.close();

        assertThrows(CompletionException.class,
                () -> service.load(playerId, "Adventurer").join());

        ProfileService restoredService = new ProfileService(storage);
        try {
            PlayerProfile restored = restoredService.load(playerId, "Adventurer").join();
            assertEquals(2, restored.level());
            assertEquals(75, restored.experience());
        } finally {
            restoredService.close();
        }
    }

    @Test
    void concurrentExperienceAwardsAreSerializedWithoutLostUpdates() {
        UUID playerId = UUID.randomUUID();
        ProfileService service = new ProfileService(new ProfileStorage(directory));
        try {
            service.load(playerId, "Adventurer").join();
            List<CompletableFuture<PlayerProfile>> updates = new ArrayList<>();
            for (int i = 0; i < 20; i++) {
                updates.add(service.addExperience(playerId, "Adventurer", 1));
            }

            CompletableFuture.allOf(updates.toArray(CompletableFuture[]::new)).join();

            PlayerProfile profile = service.load(playerId, "Adventurer").join();
            assertEquals(20, profile.experience());
        } finally {
            service.close();
        }
    }

    @Test
    void rejectsNonPositiveExperience() {
        ProfileService service = new ProfileService(new ProfileStorage(directory));
        try {
            assertThrows(CompletionException.class,
                    () -> service.addExperience(UUID.randomUUID(), "Adventurer", 0).join());
        } finally {
            service.close();
        }
    }
}
