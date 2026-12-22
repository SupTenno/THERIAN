rootProject.name = "therian"

include(
    ":plugins:therian-core",
    ":plugins:therian-worldgen",
    ":plugins:therian-structures",
)

project(":plugins:therian-core").projectDir = file("plugins/therian-core")
project(":plugins:therian-worldgen").projectDir = file("plugins/therian-worldgen")
project(":plugins:therian-structures").projectDir = file("plugins/therian-structures")
