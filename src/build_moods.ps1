# Development install into the three MO2 test mods (see install_from_zips.ps1 for the
# release-like install). Same layout, but straight from the working tree and with the
# debug readouts and the animation log switched ON:
#   Kinetic Override                       engine + settings (debug: true, animLog: true)
#   Kinetic Override - Night City Moods    the example pack
#   Kinetic Override - Test Window (dev)   CET window + clip index for the animation log
# Run with the game closed.
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$mods = 'D:\Modlists\CP 2077 My Modlist\mods'
if (Get-Process Cyberpunk2077 -ErrorAction SilentlyContinue) { throw 'The game is running. Close it first.' }
Set-Location $root

# 1. engine
$eng = "$mods\Kinetic Override"
New-Item -ItemType Directory -Force "$eng\r6\scripts", "$eng\r6\tweaks\KineticOverride" | Out-Null
Copy-Item "$root\mod\r6\scripts\KineticOverride" "$eng\r6\scripts\" -Recurse -Force
$settings = [IO.File]::ReadAllText("$root\mod\r6\tweaks\KineticOverride\KineticOverride.yaml")
foreach ($flat in 'debug', 'animLog') {
    if (-not $settings.Contains("KineticOverride.${flat}: false")) { throw "Setting $flat not found in the settings file." }
    $settings = $settings.Replace("KineticOverride.${flat}: false", "KineticOverride.${flat}: true")
}
[IO.File]::WriteAllText("$eng\r6\tweaks\KineticOverride\KineticOverride.yaml", $settings)

# 2. example pack
$pack = "$mods\Kinetic Override - Night City Moods"
New-Item -ItemType Directory -Force "$pack\archive\pc\mod", "$pack\r6\tweaks\KineticOverride" | Out-Null
& "$root\packtool\Expand-Pack.ps1" -In "$root\examples\night-city-moods\NightCityMoods.xl.src" -Out "$pack\archive\pc\mod\NightCityMoods.xl"
Copy-Item "$root\examples\night-city-moods\NightCityMoods.yaml" "$pack\r6\tweaks\KineticOverride\NightCityMoods.yaml" -Force

# 3. test window, with a clip index built from locally extracted sets (never committed)
$cet = "$mods\Kinetic Override - Test Window (dev)\bin\x64\plugins\cyber_engine_tweaks\mods\oar_probe"
New-Item -ItemType Directory -Force $cet | Out-Null
Copy-Item "$root\probes\cet\oar_probe\init.lua" "$cet\init.lua" -Force
$indexDirs = @("$root\work\loco_json", "$root\work\combat_json", "$root\work\action_json", "$root\work\stalk_json") | Where-Object { Test-Path $_ }
if ($indexDirs) { python "$root\src\make_clip_index.py" "$cet\clipindex.lua" @indexDirs }
# dev only: the Combat Wounds example rides along in the test window mod
$devTweaks = "$mods\Kinetic Override - Test Window (dev)\r6\tweaks\KineticOverride"
New-Item -ItemType Directory -Force $devTweaks | Out-Null
Copy-Item "$root\examples\combat-wounds\CombatWounds.yaml" "$devTweaks\CombatWounds.yaml" -Force
# dev only: the Corpo Drill example (moveset swap) rides along too
$devXl = "$mods\Kinetic Override - Test Window (dev)\archive\pc\mod"
New-Item -ItemType Directory -Force $devXl | Out-Null
& "$root\packtool\Expand-Pack.ps1" -In "$root\examples\corpo-drill\CorpoDrill.xl.src" -Out "$devXl\CorpoDrill.xl"
Copy-Item "$root\examples\corpo-drill\CorpoDrill.yaml" "$devTweaks\CorpoDrill.yaml" -Force

foreach ($m in $eng, $pack, "$mods\Kinetic Override - Test Window (dev)") {
    Get-ChildItem $m -Recurse -File | ForEach-Object { '{0,10}  {1}' -f $_.Length, $_.FullName.Substring($mods.Length + 1) }
}
