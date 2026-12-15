# Fresh-install test: installs the release zips as separate MO2 mods, the way a player
# would, plus the CET test window as a third mod (it is our tool, not in any zip):
#   Kinetic Override                       <- KineticOverride-<version>.zip
#   Kinetic Override - Night City Moods    <- KineticOverride-ExamplePack-NightCityMoods-<version>.zip
#   Kinetic Override - Test Window (dev)   <- probes\cet\oar_probe
# Removes the old all-in-one test mod and ticks the three mods in the test profile.
# Run with the game closed, after build_release.ps1. If MO2 is open, press F5 in it after.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$mods = 'D:\Modlists\CP 2077 My Modlist\mods'
$profile = 'D:\Modlists\CP 2077 My Modlist\profiles\Kinetic Override Test'
$old = 'Kinetic Override - ArchiveXL probe'
if (Get-Process Cyberpunk2077 -ErrorAction SilentlyContinue) { throw 'The game is running. Close it first.' }

function Fill($name, $zipPattern) {
    $dir = "$mods\$name"
    if (Test-Path $dir) { Remove-Item $dir -Recurse -Force }
    New-Item -ItemType Directory -Force $dir | Out-Null
    $zip = Get-ChildItem "$root\dist" -Filter '*.zip' | Where-Object { $_.Name -match $zipPattern } | Select-Object -First 1
    if (-not $zip) { throw "No zip matches $zipPattern. Run build_release.ps1 first." }
    Expand-Archive -Path $zip.FullName -DestinationPath $dir -Force
    "$name  <-  $($zip.Name)"
}
$names = @('Kinetic Override', 'Kinetic Override - Night City Moods', 'Kinetic Override - Test Window (dev)')
Fill $names[0] '^KineticOverride-\d[\d.]*\.zip$'
Fill $names[1] '^KineticOverride-ExamplePack-NightCityMoods-'
$cet = "$mods\$($names[2])\bin\x64\plugins\cyber_engine_tweaks\mods\oar_probe"
if (Test-Path "$mods\$($names[2])") { Remove-Item "$mods\$($names[2])" -Recurse -Force }
New-Item -ItemType Directory -Force $cet | Out-Null
Copy-Item "$root\probes\cet\oar_probe\init.lua" $cet
if (Test-Path "$mods\$old") { Remove-Item "$mods\$old" -Recurse -Force }

# Profile: drop the old mod's line and any earlier lines for the three, then add them ticked at the top.
$listPath = "$profile\modlist.txt"
Copy-Item $listPath "$root\backups\modlist-KineticOverrideTest-$(Get-Date -Format yyyyMMdd-HHmmss).txt"
$lines = [IO.File]::ReadAllLines($listPath)
$gone = @($old) + $names
$kept = $lines | Where-Object { $gone -notcontains ($_ -replace '^[+\-]', '') }
$head = @($kept | Select-Object -First 1)
$rest = @($kept | Select-Object -Skip 1)
[IO.File]::WriteAllLines($listPath, $head + ($names | ForEach-Object { "+$_" }) + $rest)

foreach ($n in $names) { Get-ChildItem "$mods\$n" -Recurse -File | ForEach-Object { '{0,10}  {1}\{2}' -f $_.Length, $n, $_.FullName.Substring("$mods\$n".Length + 1) } }
Get-Content $listPath -TotalCount 6
