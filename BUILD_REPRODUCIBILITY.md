# Reproducible build inputs

The repository uses the Gradle Wrapper pinned to 8.14.3. The wrapper JAR is the upstream Gradle 8.14.3 artifact (SHA-256 `7d3a4ac4de1c32b59bc6a4eb8ecb8e612ccd0cf1ae1e99f66902da64df296172`), and the binary distribution is checksum-pinned in `gradle/wrapper/gradle-wrapper.properties`.

CI uses Temurin Java 21.0.13 and Paper 1.21.11 build 133 (SHA-256 `2b1e11c038d4ea44d7932c3bbd00c41b120f7e5b7824dd008fdc4dd18e5e8db1`). The build fails closed if PaperMC's metadata no longer identifies that exact build and checksum.

**Remaining reproducibility limitation:** all three plugin build files still resolve `io.papermc.paper:paper-api:1.21.11-R0.1-SNAPSHOT`. This is a mutable Maven snapshot, and transitive dependency locks/verification metadata have not yet been generated. Therefore the toolchain and runtime server are pinned, but the complete dependency graph is not yet byte-for-byte reproducible. Do not label the complete build reproducible until dependency locking and artifact verification are committed from a successful wrapper build.

The Core and WorldGen workflows invoke `tools/ci/verify_gradle_wrapper.sh` before any Gradle command. It checks the wrapper JAR SHA-256, the pinned distribution URL and checksum, and the presence/executable mode of the Unix and Windows scripts. The check is configured but has not run on the current PR head because GitHub Actions jobs have not acquired a runner.

## Dependency locking status

All three independent plugin builds now enable Gradle dependency locking and expose `resolveAllDependenciesForLocking`. Lock state files have **not** been generated or committed: that requires a successful Gradle resolution on the pinned wrapper. See [Gradle dependency locking](docs/build/gradle-dependency-locking.md) for the exact commands. Until the generated `gradle.lockfile` files and dependency verification metadata are committed, the dependency graph is not fully reproducible.
