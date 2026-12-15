# Builds the release zips into dist\ (ignored by git):
#   KineticOverride-<version>.zip           the mod players install (engine + settings)
#   KineticOverride-PackTool-<version>.zip  for pack authors (group tool, example pack source)
# Neither zip contains game files. Run from anywhere; paths are relative to the repo.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$reds = Get-Content "$root\mod\r6\scripts\KineticOverride\KineticOverride.reds" -Raw
if ($reds -notmatch 'func Version\(\) -> String \{\s*return "([^"]+)"') { throw 'Version() not found in KineticOverride.reds' }
$version = $Matches[1]
$dist = "$root\dist"
$stage = "$dist\stage"
if (Test-Path $dist) { Remove-Item $dist -Recurse -Force }

# 1. The mod: unzip into the game folder (or install as one mod in a mod manager).
$m = "$stage\mod"
New-Item -ItemType Directory -Force "$m\r6\scripts", "$m\r6\tweaks" | Out-Null
Copy-Item "$root\mod\r6\scripts\KineticOverride" "$m\r6\scripts\" -Recurse
Copy-Item "$root\mod\r6\tweaks\KineticOverride" "$m\r6\tweaks\" -Recurse
Compress-Archive -Path "$m\*" -DestinationPath "$dist\KineticOverride-$version.zip"

# 2. The author kit.
$k = "$stage\kit"
New-Item -ItemType Directory -Force $k | Out-Null
Copy-Item "$root\packtool" "$k\packtool" -Recurse
Copy-Item "$root\examples" "$k\examples" -Recurse
Copy-Item "$root\README.md", "$root\LICENSE" $k
Compress-Archive -Path "$k\*" -DestinationPath "$dist\KineticOverride-PackTool-$version.zip"

# 3. Night City Moods (test / example pack), ready to install: the expanded .xl and its rules. No animation files.
$p = "$stage\moods"
New-Item -ItemType Directory -Force "$p\archive\pc\mod", "$p\r6\tweaks\KineticOverride" | Out-Null
& "$root\packtool\Expand-Pack.ps1" -In "$root\examples\night-city-moods\NightCityMoods.xl.src" -Out "$p\archive\pc\mod\NightCityMoods.xl" | Out-Null
Copy-Item "$root\examples\night-city-moods\NightCityMoods.yaml" "$p\r6\tweaks\KineticOverride\"
Compress-Archive -Path "$p\*" -DestinationPath "$dist\KineticOverride-ExamplePack-NightCityMoods-$version.zip"

Remove-Item $stage -Recurse -Force
Get-ChildItem $dist | ForEach-Object { '{0,8}  {1}' -f $_.Length, $_.Name }
