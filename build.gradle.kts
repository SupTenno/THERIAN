plugins {
    base
}

group = "net.therian"
version = "0.1.0-SNAPSHOT"

allprojects {
    repositories {
        mavenCentral()
        maven {
            name = "papermc"
            url = uri("https://repo.papermc.io/repository/maven-public/")
        }
        maven {
            name = "enginehub"
            url = uri("https://maven.enginehub.org/repo/")
        }
    }
}

subprojects {
    dependencyLocking {
        lockAllConfigurations()
    }

    tasks.withType<JavaCompile>().configureEach {
        options.encoding = "UTF-8"
        options.release.set(21)
    }

    tasks.withType<Test>().configureEach {
        useJUnitPlatform()
    }
}

tasks.register("buildAll") {
    group = "verification"
    description = "Build and test every THERIAN Paper plugin module."
    dependsOn(subprojects.map { "${it.path}:build" })
}

tasks.register("verifyAll") {
    group = "verification"
    description = "Run checks and tests for every THERIAN Paper plugin module."
    dependsOn(subprojects.map { "${it.path}:check" })
}
