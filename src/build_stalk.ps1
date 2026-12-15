# Tyger Stalk: first hand-made animation. Builds two new sets from the game's gang rifle
# sets with src\glb_author.py and examples\tyger-stalk\stalk.recipe.json, packs them into
# an archive at new paths, and installs archive + .xl + rules into the dev test mod.
# The built sets are edited copies of game files: they stay local and are never committed.
# Needs work\combat and work\action (extracted gang rifle sets).
param([switch]$NoInstall)
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$wk   = "$root\tools\WolvenKit.Console"
$game = 'D:\SteamLibrary\steamapps\common\Cyberpunk 2077'
$mods = 'D:\Modlists\CP 2077 My Modlist\mods'
$b    = "$root\work\stalk"
$rel  = 'base\animations\npc\gameplay\man_average\gang\rifle'
$new  = 'kinetic_override\tyger_stalk'
Set-Location $root
if (-not $NoInstall -and (Get-Process Cyberpunk2077 -ErrorAction SilentlyContinue)) { throw 'The game is running. Close it first.' }
if (Test-Path $b) { Remove-Item $b -Recurse -Force }
New-Item -ItemType Directory -Force "$b\src\$rel", "$b\export", "$b\archive\$new", "$b\raw\$new", "$b\out" | Out-Null

# 1. export the two source sets to glb
Copy-Item "$root\work\combat\$rel\ma_gang_rifle_locomotion_combat.anims" "$b\src\$rel\"
Copy-Item "$root\work\action\$rel\ma_gang_rifle_action_combat.anims" "$b\src\$rel\"
$env:MeshExportArgs__withMaterials = 'false'
& "$wk\WolvenKit.CLI.exe" export "$b\src" -o "$b\export" -gp $game 2>&1 | Select-String 'Error'

# 2. author: the locomotion set gets the stance and the weave, the action set the stance only
$sets = @(@('ma_gang_rifle_locomotion_combat', 'ma_tyger_stalk_locomotion', ''), @('ma_gang_rifle_action_combat', 'ma_tyger_stalk_action', 'nosway'))
foreach ($s in $sets) {
  $glb = (Get-ChildItem "$b\export" -Recurse -Filter "$($s[0]).anims.glb").FullName
  Copy-Item "$b\src\$rel\$($s[0]).anims" "$b\archive\$new\$($s[1]).anims"
  python -I src\glb_author.py $glb "$b\raw\$new\$($s[1]).anims.glb" "$root\examples\tyger-stalk\stalk.recipe.json" $s[2]
}

# 3. import the edited glb into the copies, pack
cmd /c "`"$wk\OarWkHost.exe`" `"$game`" `"$b\raw`" `"$b\archive`" Anims 2>&1" | Select-String 'Error|Imported'
& "$wk\WolvenKit.CLI.exe" pack "$b\archive" -o "$b\out" 2>&1 | Select-String 'Error|Finished'
Get-ChildItem "$b\archive\$new", "$b\out" | ForEach-Object { '{0,10}  {1}' -f $_.Length, $_.Name }
if ($NoInstall) { return }

# 4. install into the dev test mod
$dev = "$mods\Kinetic Override - Test Window (dev)"
New-Item -ItemType Directory -Force "$dev\archive\pc\mod", "$dev\r6\tweaks\KineticOverride" | Out-Null
Copy-Item "$b\out\archive.archive" "$dev\archive\pc\mod\TygerStalk.archive" -Force
& "$root\packtool\Expand-Pack.ps1" -In "$root\examples\tyger-stalk\TygerStalk.xl.src" -Out "$dev\archive\pc\mod\TygerStalk.xl"
Copy-Item "$root\examples\tyger-stalk\TygerStalk.yaml" "$dev\r6\tweaks\KineticOverride\TygerStalk.yaml" -Force
'installed ' + (Get-Date -Format 'h:mm:ss tt')
