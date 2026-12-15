# Tyger Stalk: first hand-made animation. Builds two new sets from the game's gang rifle
# sets with src\glb_author.py and examples\tyger-stalk\stalk.recipe.json, packs them into
# an archive at new paths, and installs archive + .xl + rules into the dev test mod.
# The built sets are edited copies of game files: they stay local and are never committed.
# Needs work\combat and work\action (extracted gang rifle sets).
param([switch]$NoInstall, [switch]$LayerTest)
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
Copy-Item "$root\work\combat\$rel\ma_gang_rifle_locomotion_patrolling.anims" "$b\src\$rel\"
Copy-Item "$root\work\action\$rel\ma_gang_rifle_action_combat.anims" "$b\src\$rel\"
$env:MeshExportArgs__withMaterials = 'false'
& "$wk\WolvenKit.CLI.exe" export "$b\src" -o "$b\export" -gp $game 2>&1 | Select-String 'Error'

# 2. author: the locomotion set gets the stance and the weave, the action set the stance only
# -LayerTest gives the action set a sideways lean instead (which set poses the torso?).
# Each set is stamped with its own time stretch so the animation log can name it.
$actionRecipe = if ($LayerTest) { 'layer-test.recipe.json' } else { 'stalk.recipe.json' }
# The patrolling set is included because the combat walking set has no sprint: a fighter
# who runs in a fight takes sprint_0 from the patrolling set.
$sets = @(@('ma_gang_rifle_locomotion_combat', 'ma_tyger_stalk_locomotion', 'stalk.recipe.json', 'sway', 'stamp=1.02'),
          @('ma_gang_rifle_locomotion_patrolling', 'ma_tyger_stalk_patrol', 'stalk.recipe.json', 'sway', 'stamp=1.04'),
          @('ma_gang_rifle_action_combat', 'ma_tyger_stalk_action', $actionRecipe, 'nosway', 'stamp=1.03'))
foreach ($s in $sets) {
  $glb = (Get-ChildItem "$b\export" -Recurse -Filter "$($s[0]).anims.glb").FullName
  Copy-Item "$b\src\$rel\$($s[0]).anims" "$b\archive\$new\$($s[1]).anims"
  python -I src\glb_author.py $glb "$b\raw\$new\$($s[1]).anims.glb" "$root\examples\tyger-stalk\$($s[2])" $s[3] $s[4]
}

# 3. import the edited glb into the copies, pack
cmd /c "`"$wk\OarWkHost.exe`" `"$game`" `"$b\raw`" `"$b\archive`" Anims 2>&1" | Select-String 'Error|Imported'
& "$wk\WolvenKit.CLI.exe" pack "$b\archive" -o "$b\out" 2>&1 | Select-String 'Error|Finished'
Get-ChildItem "$b\archive\$new", "$b\out" | ForEach-Object { '{0,10}  {1}' -f $_.Length, $_.Name }
# clip lengths of the built sets, for the animation log's index (local only)
$sj = "$root\work\stalk_json"
if (Test-Path $sj) { Remove-Item $sj -Recurse -Force }
New-Item -ItemType Directory -Force $sj | Out-Null
Get-ChildItem "$b\archive\$new" -Filter *.anims | ForEach-Object { & "$wk\WolvenKit.CLI.exe" convert serialize $_.FullName -o $sj 2>&1 | Out-Null }
python -I src\anims_clips.py "$b\..\action_json\ma_gang_rifle_action_combat.anims.json" "$sj\ma_tyger_stalk_action.anims.json" | Select-String 'shared:' | ForEach-Object { $_.Line.Substring(0, [Math]::Min(330, $_.Line.Length)) }
if ($NoInstall) { return }

# 4. install into the dev test mod
$dev = "$mods\Kinetic Override - Test Window (dev)"
New-Item -ItemType Directory -Force "$dev\archive\pc\mod", "$dev\r6\tweaks\KineticOverride" | Out-Null
Copy-Item "$b\out\archive.archive" "$dev\archive\pc\mod\TygerStalk.archive" -Force
& "$root\packtool\Expand-Pack.ps1" -In "$root\examples\tyger-stalk\TygerStalk.xl.src" -Out "$dev\archive\pc\mod\TygerStalk.xl"
Copy-Item "$root\examples\tyger-stalk\TygerStalk.yaml" "$dev\r6\tweaks\KineticOverride\TygerStalk.yaml" -Force
$cet = "$dev\bin\x64\plugins\cyber_engine_tweaks\mods\oar_probe"
$indexDirs = @("$root\work\loco_json", "$root\work\combat_json", "$root\work\action_json", $sj) | Where-Object { Test-Path $_ }
python "$root\src\make_clip_index.py" "$cet\clipindex.lua" @indexDirs
'installed ' + (Get-Date -Format 'h:mm:ss tt')
