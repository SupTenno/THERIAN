#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$repo_root"

expected_wrapper_jar_sha256="7d3a4ac4de1c32b59bc6a4eb8ecb8e612ccd0cf1ae1e99f66902da64df296172"
expected_distribution_sha256="bd71102213493060956ec229d946beee57158dbd89d0e62b91bca0fa2c5f3531"
expected_distribution_url='distributionUrl=https\://services.gradle.org/distributions/gradle-8.14.3-bin.zip'

actual_wrapper_jar_sha256="$(sha256sum gradle/wrapper/gradle-wrapper.jar | awk '{print $1}')"
if [[ "$actual_wrapper_jar_sha256" != "$expected_wrapper_jar_sha256" ]]; then
  echo "Gradle wrapper JAR SHA-256 mismatch: $actual_wrapper_jar_sha256" >&2
  exit 1
fi

grep -Fqx "$expected_distribution_url" gradle/wrapper/gradle-wrapper.properties
grep -Fqx "distributionSha256Sum=$expected_distribution_sha256" gradle/wrapper/gradle-wrapper.properties
test -x gradlew
test -f gradlew.bat

echo "Gradle 8.14.3 wrapper integrity verified."
