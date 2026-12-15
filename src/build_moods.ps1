# Test install of the Night City Moods example pack into the MO2 test mod.
# The pack has no archive: only the expanded .xl and the rules .yaml.
# Removes the arm-out sample pack from the test mod so only this pack is active.
# Run with the game closed.
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$mod  = 'D:\Modlists\CP 2077 My Modlist\mods\Kinetic Override - ArchiveXL probe'
if (Get-Process Cyberpunk2077 -ErrorAction SilentlyContinue) { throw 'The game is running. Close it first.' }
Set-Location $root
$am = "$mod\archive\pc\mod"; $cet = "$mod\bin\x64\plugins\cyber_engine_tweaks\mods\oar_probe"
$tw = "$mod\r6\tweaks\KineticOverride"
New-Item -ItemType Directory -Force $am, $cet, $tw, "$mod\r6\scripts" | Out-Null
foreach ($old in "$am\KineticOverrideProbe.archive", "$am\KineticOverrideProbe.xl", "$tw\KineticOverrideProbe.yaml") {
    if (Test-Path $old) { Remove-Item $old -Force }
}
& "$root\packtool\Expand-Pack.ps1" -In "$root\examples\night-city-moods\NightCityMoods.xl.src" -Out "$am\NightCityMoods.xl"
Copy-Item "$root\examples\night-city-moods\NightCityMoods.yaml" "$tw\NightCityMoods.yaml" -Force
Copy-Item "$root\probes\cet\oar_probe\init.lua" "$cet\init.lua" -Force
Copy-Item "$root\mod\r6\scripts\KineticOverride" "$mod\r6\scripts\" -Recurse -Force
# engine settings, with the debug readouts switched on for this test install only
$settings = [IO.File]::ReadAllText("$root\mod\r6\tweaks\KineticOverride\KineticOverride.yaml").Replace('KineticOverride.debug: false', 'KineticOverride.debug: true')
[IO.File]::WriteAllText("$tw\KineticOverride.yaml", $settings)
Get-ChildItem $mod -Recurse -File | ForEach-Object { '{0,10}  {1}' -f $_.Length, $_.FullName.Substring($mod.Length + 1) }
'entities in the .xl: ' + (Select-String -Path "$am\NightCityMoods.xl" -Pattern '\.ent\s*$').Count
