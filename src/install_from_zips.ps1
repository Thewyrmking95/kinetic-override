# Fresh-install test: empties the MO2 test mod and fills it ONLY from the release zips
# (engine + Night City Moods), the way a player would install them.
# -KeepTestWindow leaves the CET test window in place (it is a separate tool, not part
# of any release zip). Run with the game closed, after build_release.ps1.
param([switch]$KeepTestWindow)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$mod  = 'D:\Modlists\CP 2077 My Modlist\mods\Kinetic Override - ArchiveXL probe'
if (Get-Process Cyberpunk2077 -ErrorAction SilentlyContinue) { throw 'The game is running. Close it first.' }
$keep = if ($KeepTestWindow) { @('bin', 'meta.ini') } else { @('meta.ini') }
Get-ChildItem $mod -Force | Where-Object { $keep -notcontains $_.Name } | Remove-Item -Recurse -Force
foreach ($zip in (Get-ChildItem "$root\dist" -Filter 'KineticOverride-*.zip' | Where-Object { $_.Name -notmatch 'PackTool' })) {
    Expand-Archive -Path $zip.FullName -DestinationPath $mod -Force
    "installed from $($zip.Name)"
}
Get-ChildItem $mod -Recurse -File | ForEach-Object { '{0,10}  {1}' -f $_.Length, $_.FullName.Substring($mod.Length + 1) }
