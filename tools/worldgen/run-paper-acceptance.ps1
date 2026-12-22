[CmdletBinding()]
param(
    [string]$PythonExe = "python",
    [string]$GradleExe = "gradle",
    [int]$MemoryGb = 2,
    [switch]$AcceptMinecraftEula
)
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

function Invoke-Checked {
    param([string]$File, [string[]]$Arguments)
    & $File @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $File $($Arguments -join ' ')" }
}
function Assert-Version {
    param([string]$File, [string[]]$Arguments, [string]$Pattern, [string]$Expected)
    $output = (& $File @Arguments 2>&1 | Out-String)
    if ($LASTEXITCODE -ne 0 -or $output -notmatch $Pattern) { throw "$Expected is required. Detected: $output" }
    Write-Host $output.Trim()
}
function Test-ServerLogPattern {
    param([string[]]$Paths, [string]$Pattern)
    foreach ($path in $Paths) {
        if ((Test-Path $path) -and (Select-String -Path $path -Pattern $Pattern -Quiet)) {
            return $true
        }
    }
    return $false
}
function Merge-ServerLogs {
    param([string[]]$Paths, [string]$Destination)
    $lines = New-Object 'System.Collections.Generic.List[string]'
    foreach ($path in $Paths) {
        if (Test-Path $path) {
            foreach ($line in [System.IO.File]::ReadAllLines($path)) { $lines.Add($line) }
        }
    }
    $ordered = @($lines.ToArray() | Sort-Object)
    [System.IO.File]::WriteAllLines($Destination, [string[]]$ordered)
}

$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $repo
foreach ($path in @("tools/worldgen/requirements.txt","tools/worldgen/export_terrain_bundle.py","plugins/therian-worldgen","plugins/therian-structures")) {
    if (-not (Test-Path (Join-Path $repo $path))) { throw "Repository file is missing: $path" }
}
Assert-Version -File $PythonExe -Arguments @("--version") -Pattern "Python 3\.12\." -Expected "Python 3.12"
Assert-Version -File "java" -Arguments @("-version") -Pattern 'version "21\.' -Expected "Java 21"
Assert-Version -File $GradleExe -Arguments @("--version") -Pattern "Gradle 8\.14\.3" -Expected "Gradle 8.14.3"
if ($MemoryGb -lt 1 -or $MemoryGb -gt 64) { throw "MemoryGb must be between 1 and 64." }
if (-not $AcceptMinecraftEula) {
    throw "Review https://aka.ms/MinecraftEULA first. If you agree, rerun with -AcceptMinecraftEula."
}
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$venv = Join-Path $repo "build\worldgen-acceptance-venv"
$venvPython = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    New-Item -ItemType Directory -Force -Path (Split-Path $venv -Parent) | Out-Null
    Invoke-Checked $PythonExe @("-m","venv",$venv)
}
Invoke-Checked $venvPython @("-m","pip","install","--disable-pip-version-check","-r","tools/worldgen/requirements.txt")

Write-Host ""
Write-Host "[1/7] Python tests"
Invoke-Checked $venvPython @("-m","compileall","-q","tools")
Invoke-Checked $venvPython @("-m","unittest","discover","-s","tools/worldgen/tests","-v")
Invoke-Checked $venvPython @("-m","unittest","discover","-s","tools/worldgen/structures/tests","-v")

Write-Host ""
Write-Host "[2/7] Structure library"
Invoke-Checked $venvPython @("tools/worldgen/structures/build_library.py","--output","build/structures")
Invoke-Checked $venvPython @("tools/worldgen/structures/plan_settlement.py","--input","world-generation/structures/examples/riverside-village-site.json","--output","build/structures/riverside-village-plan.json")
if (@(Get-ChildItem "build/structures" -Filter "*.schem" -File).Count -ne 15) { throw "Expected 15 generated schematics." }
$structureCheck = @'
import json
from pathlib import Path
manifest = json.loads(Path("build/structures/manifest.json").read_text(encoding="utf-8"))
plan = json.loads(Path("build/structures/riverside-village-plan.json").read_text(encoding="utf-8"))
qa = plan["plans"][0]["qa"]
assert len(manifest["assets"]) == 15
assert qa["all_non_overlapping"] and qa["roads_avoid_other_buildings"]
assert qa["roads_avoid_own_buildings"] and qa["roads_avoid_unbuildable_terrain"]
assert qa["placed"] == 8
print("Validated 15 structures and 8 settlement placements")
'@
Invoke-Checked $venvPython @("-c",$structureCheck)

Write-Host ""
Write-Host "[3/7] Terrain generation and bundle QA"
Invoke-Checked $venvPython @("tools/worldgen/generate_surface_first_heightmap.py","--seed","20261212")
Invoke-Checked $venvPython @("tools/worldgen/validate_surface_first_heightmap.py","build/surface-first/therian-surface-first-heightmap-16bit.png")
Invoke-Checked $venvPython @("tools/worldgen/build_natural_layers.py")
Invoke-Checked $venvPython @("tools/worldgen/build_spatial_annotations.py")
Invoke-Checked $venvPython @("tools/ci/validate_spatial_annotations.py")
Invoke-Checked $venvPython @("tools/worldgen/export_terrain_bundle.py")
$terrainCheck = @'
import json
from pathlib import Path
qa = json.loads(Path("build/natural-layers/natural-layers-qa.json").read_text(encoding="utf-8"))
bundle = json.loads(Path("build/worldgen/terrain.bundle.json").read_text(encoding="utf-8"))
assert qa["all_land_cells_have_drainage"] and qa["uphill_flow_violations"] == 0
assert qa["flow_parent_links_valid"] and qa["flow_parent_accumulation_violations"] == 0
assert qa["flow_accumulation_conserved"] and qa["flow_accumulation_cells_valid"]
assert qa["flow_outlet_accumulation_cells"] == qa["land_cells"]
assert qa["river_mouths_reach_coast"] and qa["river_segments_well_formed"]
assert qa["river_channel_masks_valid"] and qa["river_parent_links_valid"]
assert qa["river_channel_edges_face_connected"] and qa["river_channel_edges_checked"] > 0
assert qa["river_channel_edge_violations"] == 0
assert qa["river_surface_parent_links_valid"]
assert qa["river_surface_flow_nonincreasing"]
assert qa["river_surface_flow_links_checked"] > 0
assert qa["river_surface_flow_uphill_violations"] == 0
assert qa["river_segments"] == qa["river_outlet_segments"] + qa["river_confluence_segments"]
assert qa["river_cells"] > 0 and qa["lake_cells"] > 0
assert qa["accepted_lakes"] > 0
assert qa["region_weights_valid"] is True
assert qa["lake_candidate_components"] >= qa["accepted_lakes"]
assert bundle["river_cells"] > 0 and bundle["lake_cells"] > 0 and bundle["tree_candidates"] > 0
assert bundle["runtime_safe_tree_candidates"] > 0
assert bundle["river_lake_water_columns_connected"]
assert bundle["river_lake_disconnected_pairs"] == 0
assert bundle["shoreline_dry_land_above_water"]
assert bundle["shoreline_submerged_bank_pairs"] == 0
assert bundle["shoreline_ocean_submerged_banks"] == 0
assert bundle["shoreline_river_submerged_banks"] == 0
assert bundle["shoreline_lake_submerged_banks"] == 0
assert bundle["shoreline_boundary_pairs"] > 0
assert bundle["lake_surfaces_level"]
assert bundle["lake_surface_nonflat_components"] == 0
assert bundle["depression_depth_consistent"]
assert bundle["depression_depth_cells"] > 0
assert bundle["depression_depth_max_blocks"] > 0
assert bundle["river_mask_supported_by_centerline"]
assert bundle["river_mask_cells_checked"] > 0
assert bundle["river_mask_unsupported_cells"] == 0
assert bundle["river_mask_max_centerline_distance"] <= 2.0
assert bundle["lake_surface_components"] > 0
checksum = Path("build/worldgen/terrain.bundle.sha256").read_text(encoding="ascii").strip()
digest, filename = checksum.split("  ", 1)
assert digest == bundle["sha256"] and filename == "terrain.bundle"
assert bundle["spawn"]["status"] == "algorithmic_safe_spawn_candidate_not_lore_approved"
print(json.dumps({"sha256":bundle["sha256"],"spawn":bundle["spawn"],
                  "river_cells":bundle["river_cells"],"lake_cells":bundle["lake_cells"]},
                 ensure_ascii=False, indent=2))
'@
Invoke-Checked $venvPython @("-c",$terrainCheck)

Write-Host ""
Write-Host "[4/7] Java builds and unit tests"
Invoke-Checked $GradleExe @("--no-daemon","-p","plugins/therian-worldgen","clean","test","build")
Invoke-Checked $GradleExe @("--no-daemon","-p","plugins/therian-structures","clean","test","build")

Write-Host ""
Write-Host "[5/7] Download and checksum official server dependencies"
$headers = @{ "User-Agent" = "THERIAN-WorldGen-local-acceptance/1.0 (https://github.com/SupTenno/THERIAN)" }
$paperBuilds = Invoke-RestMethod -Uri "https://fill.papermc.io/v3/projects/paper/versions/1.21.11/builds" -Headers $headers
$stable = @($paperBuilds | Where-Object { $_.channel -eq "STABLE" } | Select-Object -First 1)
if ($stable.Count -eq 0) { throw "No stable Paper 1.21.11 build was returned." }
$paperDownload = $stable[0].downloads.'server:default'
if (-not $paperDownload.url -or -not $paperDownload.checksums.sha256) { throw "Paper download metadata is incomplete." }
$weVersion = Invoke-RestMethod -Uri "https://api.modrinth.com/v2/version/2YDdVDmG" -Headers $headers
$weFile = @($weVersion.files | Where-Object { $_.primary -eq $true } | Select-Object -First 1)
if ($weFile.Count -eq 0) { throw "WorldEdit 7.3.19 primary Bukkit artifact not found." }

$runId = Get-Date -Format "yyyyMMdd-HHmmss"
$serverRoot = Join-Path $repo "build\paper-worldgen-acceptance-$runId"
New-Item -ItemType Directory -Force -Path $serverRoot | Out-Null
$paperPath = Join-Path $serverRoot "paper.jar"
$wePath = Join-Path $serverRoot "worldedit-bukkit.jar"
Invoke-WebRequest -Uri $paperDownload.url -Headers $headers -OutFile $paperPath
Invoke-WebRequest -Uri $weFile[0].url -Headers $headers -OutFile $wePath
$paperHash = (Get-FileHash $paperPath -Algorithm SHA256).Hash.ToLowerInvariant()
$weHash = (Get-FileHash $wePath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($paperHash -ne $paperDownload.checksums.sha256.ToLowerInvariant()) { throw "Paper SHA-256 mismatch." }
if ($weHash -ne $weFile[0].hashes.sha256.ToLowerInvariant()) { throw "WorldEdit SHA-256 mismatch." }
Write-Host "Paper 1.21.11 build $($stable[0].id): $paperHash"
Write-Host "WorldEdit $($weVersion.version_number): $weHash"

Write-Host ""
Write-Host "[6/7] Prepare isolated test server"
$pluginsDir = Join-Path $serverRoot "plugins"
$worldgenDataDir = Join-Path $pluginsDir "THERIANWorldGen"
$schematicsDir = Join-Path $pluginsDir "THERIANStructures\schematics"
New-Item -ItemType Directory -Force -Path $worldgenDataDir,$schematicsDir | Out-Null
Copy-Item $wePath (Join-Path $pluginsDir "worldedit-bukkit.jar")
Copy-Item "plugins/therian-worldgen/build/libs/therian-worldgen-0.1.0-SNAPSHOT.jar" (Join-Path $pluginsDir "therian-worldgen.jar")
Copy-Item "plugins/therian-structures/build/libs/therian-structures-0.1.0-SNAPSHOT.jar" (Join-Path $pluginsDir "therian-structures.jar")
Copy-Item "build/worldgen/terrain.bundle" (Join-Path $worldgenDataDir "terrain.bundle")
Copy-Item "build/worldgen/terrain.bundle.sha256" (Join-Path $worldgenDataDir "terrain.bundle.sha256")
Copy-Item "build/structures/*.schem" $schematicsDir -Force
Set-Content -Path (Join-Path $serverRoot "eula.txt") -Value "eula=true" -Encoding ascii
@"
level-name=therian
server-port=25566
server-ip=127.0.0.1
online-mode=false
max-players=1
view-distance=2
simulation-distance=2
spawn-protection=0
max-tick-time=60000
"@ | Set-Content -Path (Join-Path $serverRoot "server.properties") -Encoding ascii
@"
worlds:
  therian:
    generator: THERIANWorldGen
"@ | Set-Content -Path (Join-Path $serverRoot "bukkit.yml") -Encoding ascii

Write-Host ""
Write-Host "[7/7] Start Paper and run in-game acceptance"
$logPath = Join-Path $serverRoot "paper-worldgen.log"
$stdoutLogPath = Join-Path $serverRoot "paper-worldgen.stdout.log"
$stderrLogPath = Join-Path $serverRoot "paper-worldgen.stderr.log"
$logPaths = @($stdoutLogPath, $stderrLogPath)
$psi = [System.Diagnostics.ProcessStartInfo]::new()
$psi.FileName = "java"
$psi.Arguments = "-Xms$($MemoryGb)G -Xmx$($MemoryGb)G -jar paper.jar --nogui"
$psi.WorkingDirectory = $serverRoot
$psi.UseShellExecute = $false
$psi.RedirectStandardInput = $true
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError = $true
$psi.CreateNoWindow = $true
$process = [System.Diagnostics.Process]::new()
$process.StartInfo = $psi
$stdoutHandler = [System.Diagnostics.DataReceivedEventHandler]{
    param($sender,$eventArgs)
    if ($null -ne $eventArgs.Data) {
        $line = [DateTime]::UtcNow.ToString("o") + " [stdout] " + $eventArgs.Data + [Environment]::NewLine
        [System.IO.File]::AppendAllText($stdoutLogPath, $line)
    }
}
$stderrHandler = [System.Diagnostics.DataReceivedEventHandler]{
    param($sender,$eventArgs)
    if ($null -ne $eventArgs.Data) {
        $line = [DateTime]::UtcNow.ToString("o") + " [stderr] " + $eventArgs.Data + [Environment]::NewLine
        [System.IO.File]::AppendAllText($stderrLogPath, $line)
    }
}
$process.add_OutputDataReceived($stdoutHandler)
$process.add_ErrorDataReceived($stderrHandler)
[System.IO.File]::WriteAllText($logPath,"")
[System.IO.File]::WriteAllText($stdoutLogPath,"")
[System.IO.File]::WriteAllText($stderrLogPath,"")
if (-not $process.Start()) { throw "Could not start Paper." }
$process.BeginOutputReadLine()
$process.BeginErrorReadLine()

try {
    $ready = $false
    for ($i=0; $i -lt 180; $i++) {
        Start-Sleep -Seconds 2
        if ($process.HasExited) { throw "Paper exited during startup. Log: $logPath" }
        if (Test-ServerLogPattern -Paths $logPaths -Pattern "Done \(") { $ready=$true; break }
    }
    if (-not $ready) { throw "Paper startup timed out. Log: $logPath" }
    if (-not (Test-ServerLogPattern -Paths $logPaths -Pattern "Loaded THERIAN structure service")) {
        throw "THERIANStructures did not enable. Log: $logPath"
    }
    $process.StandardInput.WriteLine("therianstructures validate")
    $structuresOk = $false
    for ($i=0; $i -lt 45; $i++) {
        Start-Sleep -Seconds 2
        if (Test-ServerLogPattern -Paths $logPaths -Pattern "Validated 15 THERIAN schematics with WorldEdit\.") { $structuresOk=$true; break }
        if (Test-ServerLogPattern -Paths $logPaths -Pattern "Schematic validation failed") { throw "Schematic validation failed. Log: $logPath" }
        if ($process.HasExited) { throw "Paper exited during structure validation. Log: $logPath" }
    }
    if (-not $structuresOk) { throw "Structure validation timed out. Log: $logPath" }

    $process.StandardInput.WriteLine("therianworldgen verify")
    $worldgenOk = $false
    for ($i=0; $i -lt 60; $i++) {
        Start-Sleep -Seconds 2
        if (Test-ServerLogPattern -Paths $logPaths -Pattern "Worldgen grid verification passed") { $worldgenOk=$true; break }
        if (Test-ServerLogPattern -Paths $logPaths -Pattern "Worldgen verification failed") { throw "WorldGen acceptance failed. Log: $logPath" }
        if ($process.HasExited) { throw "Paper exited during WorldGen verification. Log: $logPath" }
    }
    if (-not $worldgenOk) { throw "WorldGen verification timed out. Log: $logPath" }

    $process.StandardInput.WriteLine("stop")
    if (-not $process.WaitForExit(120000)) { throw "Paper did not stop cleanly within 120 seconds." }
    $process.WaitForExit()
}
catch {
    if (-not $process.HasExited) {
        try { $process.StandardInput.WriteLine("stop") } catch {}
        if (-not $process.WaitForExit(30000)) { $process.Kill() }
    }
    throw
}
finally {
    $process.WaitForExit()
    Merge-ServerLogs -Paths $logPaths -Destination $logPath
    $process.Dispose()
}
$verificationLine = Select-String -Path $logPath -Pattern "Worldgen grid verification passed" | Select-Object -Last 1
if ($null -ne $verificationLine) { Write-Host $verificationLine.Line }

$worldPath = Join-Path $serverRoot "therian"
if (-not (Test-Path $worldPath)) { throw "Paper did not save the expected world: $worldPath" }
Write-Host ""
Write-Host "QA world: $worldPath"
Write-Host "Server log: $logPath"
Write-Host "Paper SHA-256: $paperHash"
Write-Host "WorldEdit SHA-256: $weHash"
Write-Host "This is a temporary QA save; visual inspection and full-raster load testing remain required."
