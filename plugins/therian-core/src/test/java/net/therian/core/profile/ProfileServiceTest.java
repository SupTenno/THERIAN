package net.therian.core.profile;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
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
    void serviceLoadMigratesLegacyProfileBeforePublishingReadyState() throws IOException {
        UUID playerId = UUID.randomUUID();
        Files.createDirectories(directory);
        Path legacyFile = directory.resolve(playerId + ".properties");
        Files.writeString(legacyFile, "schema=1\\n"
                + "uuid=" + playerId + "\\n"
                + "name=LegacyPlayer\\n"
                + "level=2\\n"
                + "experience=75\\n"
                + "strength=6\\n"
                + "vitality=7\\n"
                + "agility=8\\n"
                + "intelligence=9\\n");

        ProfileService service = new ProfileService(new ProfileStorage(directory));
        try {
            PlayerProfile loaded = service.load(playerId, "ReturningPlayer").join();

            assertEquals(2, loaded.level());
            assertEquals(75, loaded.experience());
            assertEquals(ProfileState.READY, service.state(playerId));
            assertTrue(Files.readString(legacyFile).contains("schema=2"),
                    "The service must persist the migrated format before publishing the profile");
            assertTrue(Files.readString(legacyFile).contains("weapon_mastery="));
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
    void queuedLoadRemainsLoadingAfterPreviousUnloadCompletes() throws Exception {
        UUID playerId = UUID.randomUUID();
        java.util.concurrent.atomic.AtomicInteger loads = new java.util.concurrent.atomic.AtomicInteger();
        java.util.concurrent.atomic.AtomicInteger saves = new java.util.concurrent.atomic.AtomicInteger();
        CountDownLatch unloadSaveStarted = new CountDownLatch(1);
        CountDownLatch allowUnloadSave = new CountDownLatch(1);
        CountDownLatch secondLoadStarted = new CountDownLatch(1);
        CountDownLatch allowSecondLoad = new CountDownLatch(1);
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) throws IOException {
                if (loads.incrementAndGet() == 2) {
                    secondLoadStarted.countDown();
                    try {
                        if (!allowSecondLoad.await(2, TimeUnit.SECONDS)) {
                            throw new IOException("Timed out waiting for second load release");
                        }
                    } catch (InterruptedException exception) {
                        Thread.currentThread().interrupt();
                        throw new IOException("Interrupted", exception);
                    }
                }
                return PlayerProfile.create(id, name);
            }

            @Override
            public void save(PlayerProfile profile) throws IOException {
                if (saves.incrementAndGet() == 2) {
                    unloadSaveStarted.countDown();
                    try {
                        if (!allowUnloadSave.await(2, TimeUnit.SECONDS)) {
                            throw new IOException("Timed out waiting for unload save release");
                        }
                    } catch (InterruptedException exception) {
                        Thread.currentThread().interrupt();
                        throw new IOException("Interrupted", exception);
                    }
                }
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(playerId, "Adventurer").join();
            CompletableFuture<Void> unloading = service.unload(playerId);
            assertTrue(unloadSaveStarted.await(2, TimeUnit.SECONDS));

            CompletableFuture<PlayerProfile> reloading = service.load(playerId, "Adventurer");
            allowUnloadSave.countDown();
            assertTrue(secondLoadStarted.await(2, TimeUnit.SECONDS));
            assertEquals(ProfileState.LOADING, service.state(playerId));

            allowSecondLoad.countDown();
            unloading.join();
            reloading.join();
            assertEquals(ProfileState.READY, service.state(playerId));
        } finally {
            allowUnloadSave.countDown();
            allowSecondLoad.countDown();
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
    void persistedReadFindsSkillWhenRepositoryWriteCompletedBeforeReportingFailure() {
        UUID playerId = UUID.randomUUID();
        java.util.concurrent.atomic.AtomicReference<PlayerProfile> persisted =
                new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.atomic.AtomicBoolean failAfterWrite =
                new java.util.concurrent.atomic.AtomicBoolean();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) {
                PlayerProfile current = persisted.get();
                return current == null ? PlayerProfile.create(id, name) : current.withName(name);
            }

            @Override
            public void save(PlayerProfile profile) throws IOException {
                persisted.set(profile);
                if (failAfterWrite.getAndSet(false)) {
                    throw new IOException("Simulated ambiguous post-write failure");
                }
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(playerId, "Adventurer").join();
            failAfterWrite.set(true);

            assertThrows(CompletionException.class,
                    () -> service.learnSkill(playerId, "Adventurer", "therian:mage/arcane_bolt").join());

            assertFalse(service.snapshot(playerId, "Adventurer").join().learnedSkills()
                    .contains("therian:mage/arcane_bolt"));
            assertTrue(service.readPersisted(playerId, "Adventurer").join().learnedSkills()
                    .contains("therian:mage/arcane_bolt"));
            assertTrue(service.snapshot(playerId, "Adventurer").join().learnedSkills()
                    .contains("therian:mage/arcane_bolt"));
        } finally {
            service.close();
        }

        ProfileService restoredService = new ProfileService(repository);
        try {
            assertTrue(restoredService.load(playerId, "Adventurer").join().learnedSkills()
                    .contains("therian:mage/arcane_bolt"));
        } finally {
            restoredService.close();
        }
    }

    @Test
    void persistedReadConfirmsSkillWasNotWrittenWhenSaveFailsBeforeCommit() {
        UUID playerId = UUID.randomUUID();
        java.util.concurrent.atomic.AtomicReference<PlayerProfile> persisted =
                new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.atomic.AtomicBoolean failBeforeWrite =
                new java.util.concurrent.atomic.AtomicBoolean();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) {
                PlayerProfile current = persisted.get();
                return current == null ? PlayerProfile.create(id, name) : current.withName(name);
            }

            @Override
            public void save(PlayerProfile profile) throws IOException {
                if (failBeforeWrite.getAndSet(false)) {
                    throw new IOException("Simulated pre-write failure");
                }
                persisted.set(profile);
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(playerId, "Adventurer").join();
            failBeforeWrite.set(true);

            assertThrows(CompletionException.class,
                    () -> service.learnSkill(playerId, "Adventurer", "therian:mage/arcane_bolt").join());

            assertFalse(service.readPersisted(playerId, "Adventurer").join().learnedSkills()
                    .contains("therian:mage/arcane_bolt"));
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
    void shutdownAttemptsToSaveEveryCachedProfileAfterOneSaveFails() {
        java.util.concurrent.atomic.AtomicInteger saves = new java.util.concurrent.atomic.AtomicInteger();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) {
                return PlayerProfile.create(id, name);
            }

            @Override
            public void save(PlayerProfile profile) throws IOException {
                if (saves.incrementAndGet() == 3) {
                    throw new IOException("Simulated shutdown write failure");
                }
            }
        };
        ProfileService service = new ProfileService(repository);
        service.load(UUID.randomUUID(), "First").join();
        service.load(UUID.randomUUID(), "Second").join();

        assertThrows(IllegalStateException.class, service::close);
        assertEquals(4, saves.get(), "Both cached profiles must be attempted during shutdown");
    }

    @Test
    void shutdownWaitsForAcceptedOperationsAndRejectsNewOnes() throws Exception {
        UUID playerId = UUID.randomUUID();
        CountDownLatch loadStarted = new CountDownLatch(1);
        CountDownLatch allowLoad = new CountDownLatch(1);
        java.util.concurrent.atomic.AtomicReference<PlayerProfile> lastSaved =
                new java.util.concurrent.atomic.AtomicReference<>();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) throws IOException {
                loadStarted.countDown();
                try {
                    if (!allowLoad.await(3, TimeUnit.SECONDS)) {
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
                lastSaved.set(profile);
            }
        };
        ProfileService service = new ProfileService(repository, Duration.ofSeconds(3));
        CompletableFuture<PlayerProfile> loading = service.load(playerId, "Adventurer");
        assertTrue(loadStarted.await(2, TimeUnit.SECONDS));

        java.util.concurrent.CountDownLatch closeStarted = new java.util.concurrent.CountDownLatch(1);
        java.util.concurrent.CountDownLatch closeFinished = new java.util.concurrent.CountDownLatch(1);
        java.util.concurrent.atomic.AtomicReference<Throwable> closeError =
                new java.util.concurrent.atomic.AtomicReference<>();
        Thread closer = new Thread(() -> {
            closeStarted.countDown();
            try {
                service.close();
            } catch (Throwable throwable) {
                closeError.set(throwable);
            } finally {
                closeFinished.countDown();
            }
        });
        closer.start();
        assertTrue(closeStarted.await(1, TimeUnit.SECONDS));

        List<CompletableFuture<PlayerProfile>> accepted = new ArrayList<>();
        CompletableFuture<PlayerProfile> rejected = null;
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(2);
        while (System.nanoTime() < deadline) {
            CompletableFuture<PlayerProfile> attempt =
                    service.addExperience(playerId, "Adventurer", 1);
            if (attempt.isCompletedExceptionally()) {
                rejected = attempt;
                break;
            }
            accepted.add(attempt);
            Thread.sleep(5);
        }

        allowLoad.countDown();
        assertNotNull(rejected, "A new operation must be rejected once shutdown begins");
        PlayerProfile expectedFinalProfile = loading.join();
        for (CompletableFuture<PlayerProfile> update : accepted) {
            expectedFinalProfile = update.join();
        }
        assertTrue(closeFinished.await(3, TimeUnit.SECONDS));
        assertNull(closeError.get());
        assertEquals(expectedFinalProfile, lastSaved.get(),
                "The final save must include every operation accepted before shutdown");
        closer.join();
    }

    @Test
    void forcedShutdownCompletesFuturesForQueuedOperations() throws Exception {
        UUID playerId = UUID.randomUUID();
        CountDownLatch loadStarted = new CountDownLatch(1);
        CountDownLatch allowLoadToFinish = new CountDownLatch(1);
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) {
                loadStarted.countDown();
                boolean interrupted = false;
                while (true) {
                    try {
                        allowLoadToFinish.await();
                        break;
                    } catch (InterruptedException exception) {
                        interrupted = true;
                    }
                }
                if (interrupted) Thread.currentThread().interrupt();
                return PlayerProfile.create(id, name);
            }

            @Override
            public void save(PlayerProfile profile) {
                // No-op: this test isolates executor queue shutdown behavior.
            }
        };
        ProfileService service = new ProfileService(repository, Duration.ofMillis(100));
        CompletableFuture<PlayerProfile> loading = service.load(playerId, "Adventurer");
        assertTrue(loadStarted.await(2, TimeUnit.SECONDS));
        CompletableFuture<PlayerProfile> queued =
                service.addExperience(playerId, "Adventurer", 10);

        try {
            assertThrows(IllegalStateException.class, service::close);
            assertTrue(queued.isCompletedExceptionally(),
                    "A task removed from the executor queue must not leave its future pending");
            assertThrows(IllegalStateException.class, service::close,
                    "A repeated close must report that the original final-save task was cancelled");
        } finally {
            allowLoadToFinish.countDown();
        }

        assertEquals(playerId, loading.get(2, TimeUnit.SECONDS).playerId());
        assertEquals(ProfileState.READY, service.state(playerId));
        assertThrows(CompletionException.class, queued::join);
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
    void failedWeaponMasteryWriteKeepsPersistedStateAvailableForRetry() {
        UUID playerId = UUID.randomUUID();
        java.util.concurrent.atomic.AtomicReference<PlayerProfile> persisted =
                new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.atomic.AtomicBoolean failBeforeWrite =
                new java.util.concurrent.atomic.AtomicBoolean();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) {
                PlayerProfile current = persisted.get();
                return current == null ? PlayerProfile.create(id, name) : current.withName(name);
            }

            @Override
            public void save(PlayerProfile profile) throws IOException {
                if (failBeforeWrite.getAndSet(false)) {
                    throw new IOException("Simulated mastery write failure before commit");
                }
                persisted.set(profile);
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(playerId, "Adventurer").join();
            failBeforeWrite.set(true);

            assertThrows(CompletionException.class,
                    () -> service.addWeaponMastery(playerId, "Adventurer", "therian:sword", 1).join());
            assertEquals(ProfileState.READY, service.state(playerId));

            PlayerProfile retried = service.addWeaponMastery(
                    playerId, "Adventurer", "therian:sword", 1).join();
            assertEquals(1, retried.weaponMastery().get("therian:sword"));
            assertEquals(retried, persisted.get());
        } finally {
            service.close();
        }
    }

    @Test
    void ambiguousExperienceWriteIsReconciledBeforeNextAward() {
        UUID playerId = UUID.randomUUID();
        java.util.concurrent.atomic.AtomicReference<PlayerProfile> persisted =
                new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.atomic.AtomicBoolean failAfterWrite =
                new java.util.concurrent.atomic.AtomicBoolean();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) {
                PlayerProfile current = persisted.get();
                return current == null ? PlayerProfile.create(id, name) : current.withName(name);
            }

            @Override
            public void save(PlayerProfile profile) throws IOException {
                persisted.set(profile);
                if (failAfterWrite.getAndSet(false)) {
                    throw new IOException("Simulated experience write failure after commit");
                }
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(playerId, "Adventurer").join();
            failAfterWrite.set(true);

            PlayerProfile reconciled = service.addExperience(playerId, "Adventurer", 10).join();
            assertEquals(10, reconciled.experience());

            PlayerProfile next = service.addExperience(playerId, "Adventurer", 15).join();
            assertEquals(25, next.experience());
            assertEquals(next, persisted.get());
        } finally {
            service.close();
        }
    }

    @Test
    void ambiguousSkillWriteIsReconciledBeforeAnotherProfileMutation() {
        UUID playerId = UUID.randomUUID();
        java.util.concurrent.atomic.AtomicReference<PlayerProfile> persisted =
                new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.atomic.AtomicBoolean failAfterWrite =
                new java.util.concurrent.atomic.AtomicBoolean();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) {
                PlayerProfile current = persisted.get();
                return current == null ? PlayerProfile.create(id, name) : current.withName(name);
            }

            @Override
            public void save(PlayerProfile profile) throws IOException {
                persisted.set(profile);
                if (failAfterWrite.getAndSet(false)) {
                    throw new IOException("Simulated skill write failure after commit");
                }
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(playerId, "Adventurer").join();
            failAfterWrite.set(true);

            PlayerProfile learned = service.learnSkill(
                    playerId, "Adventurer", "therian:shadow_bolt").join();
            assertTrue(learned.learnedSkills().contains("therian:shadow_bolt"));

            PlayerProfile next = service.addExperience(playerId, "Adventurer", 10).join();
            assertTrue(next.learnedSkills().contains("therian:shadow_bolt"));
            assertEquals(next, persisted.get());
        } finally {
            service.close();
        }
    }

    @Test
    void ambiguousWeaponMasteryWriteIsReconciledBeforeNextAward() {
        UUID playerId = UUID.randomUUID();
        java.util.concurrent.atomic.AtomicReference<PlayerProfile> persisted =
                new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.atomic.AtomicBoolean failAfterWrite =
                new java.util.concurrent.atomic.AtomicBoolean();
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) {
                PlayerProfile current = persisted.get();
                return current == null ? PlayerProfile.create(id, name) : current.withName(name);
            }

            @Override
            public void save(PlayerProfile profile) throws IOException {
                persisted.set(profile);
                if (failAfterWrite.getAndSet(false)) {
                    throw new IOException("Simulated mastery write failure after commit");
                }
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(playerId, "Adventurer").join();
            failAfterWrite.set(true);

            PlayerProfile reconciled = service.addWeaponMastery(
                    playerId, "Adventurer", "therian:sword", 1).join();
            assertEquals(1, reconciled.weaponMastery().get("therian:sword"));

            PlayerProfile next = service.addWeaponMastery(
                    playerId, "Adventurer", "therian:sword", 1).join();
            assertEquals(2, next.weaponMastery().get("therian:sword"));
            assertEquals(next, persisted.get());
        } finally {
            service.close();
        }
    }

    @Test
    void queuedMasteryAwardsDoNotLoseSequentialUpdates() {
        UUID playerId = UUID.randomUUID();
        ProfileService service = new ProfileService(new ProfileStorage(directory));
        try {
            service.load(playerId, "Adventurer").join();
            List<CompletableFuture<PlayerProfile>> awards = new ArrayList<>();
            for (int i = 0; i < 20; i++) {
                awards.add(service.addWeaponMastery(playerId, "Adventurer", "therian:sword", 1));
            }

            CompletableFuture.allOf(awards.toArray(CompletableFuture[]::new)).join();

            PlayerProfile profile = service.snapshot(playerId, "Adventurer").join();
            assertEquals(20, profile.weaponMastery().get("therian:sword"));
        } finally {
            service.close();
        }
    }

    @Test
    void masteryAwardSubmittedBeforeQuitIsPersistedBeforeUnloadCompletes() throws Exception {
        UUID playerId = UUID.randomUUID();
        java.util.concurrent.atomic.AtomicReference<PlayerProfile> persisted =
                new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.atomic.AtomicInteger saves = new java.util.concurrent.atomic.AtomicInteger();
        CountDownLatch masterySaveStarted = new CountDownLatch(1);
        CountDownLatch allowMasterySave = new CountDownLatch(1);
        ProfileRepository repository = new ProfileRepository() {
            @Override
            public PlayerProfile load(UUID id, String name) {
                PlayerProfile current = persisted.get();
                return current == null ? PlayerProfile.create(id, name) : current.withName(name);
            }

            @Override
            public void save(PlayerProfile profile) throws IOException {
                if (saves.incrementAndGet() == 2) {
                    masterySaveStarted.countDown();
                    try {
                        if (!allowMasterySave.await(2, TimeUnit.SECONDS)) {
                            throw new IOException("Timed out waiting for mastery save release");
                        }
                    } catch (InterruptedException exception) {
                        Thread.currentThread().interrupt();
                        throw new IOException("Interrupted", exception);
                    }
                }
                persisted.set(profile);
            }
        };
        ProfileService service = new ProfileService(repository);
        try {
            service.load(playerId, "Adventurer").join();
            CompletableFuture<PlayerProfile> award =
                    service.addWeaponMastery(playerId, "Adventurer", "therian:sword", 1);
            assertTrue(masterySaveStarted.await(2, TimeUnit.SECONDS));

            CompletableFuture<Void> unloading = service.unload(playerId);
            assertFalse(unloading.isDone(), "Unload must wait behind the accepted mastery save");

            allowMasterySave.countDown();
            assertEquals(1, award.join().weaponMastery().get("therian:sword"));
            unloading.join();

            ProfileService restoredService = new ProfileService(repository);
            try {
                PlayerProfile restored = restoredService.load(playerId, "Adventurer").join();
                assertEquals(1, restored.weaponMastery().get("therian:sword"));
            } finally {
                restoredService.close();
            }
        } finally {
            allowMasterySave.countDown();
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
