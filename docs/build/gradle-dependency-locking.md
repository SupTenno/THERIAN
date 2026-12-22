# Gradle dependency locks

Core, WorldGen and Structures are independent Gradle builds. Each build owns its
own dependency lock state; do not generate a single lock file at the repository
root and assume it covers the included builds.

Each plugin build enables `lockAllConfigurations()` and exposes
`resolveAllDependenciesForLocking`, which resolves every resolvable
configuration. Generate lock state with the pinned repository Wrapper:

```sh
./gradlew --no-daemon -p plugins/therian-core resolveAllDependenciesForLocking --write-locks
./gradlew --no-daemon -p plugins/therian-worldgen resolveAllDependenciesForLocking --write-locks
./gradlew --no-daemon -p plugins/therian-structures resolveAllDependenciesForLocking --write-locks
```

Review and commit the generated `gradle.lockfile` in each plugin build directory.
Do not commit an empty or hand-written lock file. Run the same commands again
without `--write-locks` in a clean checkout and run the normal build/tests to
confirm the committed state is sufficient.

Lock files pin module versions, not artifact bytes. Dependency verification
metadata (checksums/signatures) is a separate follow-up and must be generated
from the actual resolved artifacts. In particular, the Paper API coordinate is
currently a SNAPSHOT; a lock entry alone does not make a changing snapshot's
bytes immutable.

The Python generator dependencies are separate from Gradle and must be locked
with a Python-native lock workflow, including transitive dependencies and hashes.
