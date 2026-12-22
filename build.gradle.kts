import org.gradle.api.tasks.GradleBuild

plugins {
    base
}

val pluginBuilds = mapOf(
    "core" to "plugins/therian-core",
    "worldgen" to "plugins/therian-worldgen",
    "structures" to "plugins/therian-structures"
)

pluginBuilds.forEach { (module, path) ->
    tasks.register<GradleBuild>("${module}Clean") {
        group = "therian"
        description = "Clean the ${module} plugin build."
        dir = file(path)
        tasks = listOf("clean")
    }
    tasks.register<GradleBuild>("${module}Test") {
        group = "therian"
        description = "Run unit tests for the ${module} plugin."
        dir = file(path)
        tasks = listOf("test")
    }
    tasks.register<GradleBuild>("${module}Build") {
        group = "therian"
        description = "Build the ${module} plugin and run its verification tasks."
        dir = file(path)
        tasks = listOf("build")
    }
}

tasks.register("cleanAll") {
    group = "therian"
    description = "Clean every first-party Paper plugin."
    dependsOn(pluginBuilds.keys.map { "${it}Clean" })
}

tasks.register("testAll") {
    group = "verification"
    description = "Run unit tests in every first-party Paper plugin."
    dependsOn(pluginBuilds.keys.map { "${it}Test" })
}

pluginBuilds.keys.forEach { module ->
    tasks.named("${module}Build") {
        dependsOn("cleanAll")
    }
}

tasks.register("buildAll") {
    group = "build"
    description = "Build every first-party Paper plugin."
    dependsOn("cleanAll")
    dependsOn(pluginBuilds.keys.map { "${it}Build" })
}

tasks.register("verifyAll") {
    group = "verification"
    description = "Clean and build every first-party plugin, including its unit tests."
    dependsOn("buildAll")
}
