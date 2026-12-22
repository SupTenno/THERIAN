# Gradle dependency locking

Core, WorldGen and Structures are separate Gradle builds. Each build enables
`dependencyLocking { lockAllConfigurations() }` and exposes the
`resolveAllDependenciesForLocking` task.

After GitHub Actions can successfully resolve dependencies with the pinned
Gradle wrapper, generate lock state from the repository root:

```bash
./gradlew -p plugins/therian-core --write-locks resolveAllDependenciesForLocking
./gradlew -p plugins/therian-worldgen --write-locks resolveAllDependenciesForLocking
./gradlew -p plugins/therian-structures --write-locks resolveAllDependenciesForLocking
```

Review and commit the generated `gradle.lockfile` in each plugin project.
Do not hand-write or commit empty lock files. Re-run each module's clean test
build after the lock state is committed.

Dependency locking records selected module versions; it does not verify artifact
bytes. Generate and commit Gradle dependency verification metadata separately
after a successful, reviewed resolution. The Paper API coordinate is currently
`1.21.11-R0.1-SNAPSHOT`; locking must capture the resolved timestamped version,
and the remaining snapshot/metadata behavior must be reviewed before claiming
byte-for-byte reproducibility.

No lock state or verification metadata is claimed by this change.
