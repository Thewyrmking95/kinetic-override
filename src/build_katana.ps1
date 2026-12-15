# Katana test: carries Skyrim attack clips (decoded by src\hkx_spline.py) onto the game's
# NPC katana combo with src\hkx_retarget.py, packs the result at a new path and installs
# archive + .xl + rule into the dev test mod.
# LOCAL TEST ONLY. The Skyrim clips are another author's mod and the built set is an
# edited copy of a game file: neither is ever committed or released.
# Needs: work\action (extracted katana set), work\skyrim\skeleton.hkx, work\skyrim\map.json
# ({ "clips": { "<game clip>": "<path to .hkx>" } }), work\katana\KatanaTest.xl.src and .yaml.
param([switch]$NoInstall)
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$wk   = "$root\tools\WolvenKit.Console"
$game = 'D:\SteamLibrary\steamapps\common\Cyberpunk 2077'
$mods = 'D:\Modlists\CP 2077 My Modlist\mods'
$b    = "$root\work\katana"
$rel  = 'base\animations\npc\gameplay\man_average\corpo\katana'
$new  = 'kinetic_override\katana_test'
Set-Location $root
if (-not $NoInstall -and (Get-Process Cyberpunk2077 -ErrorAction SilentlyContinue)) { throw 'The game is running. Close it first.' }
foreach ($d in 'src', 'export', 'archive', 'raw', 'out') { if (Test-Path "$b\$d") { Remove-Item "$b\$d" -Recurse -Force } }
New-Item -ItemType Directory -Force "$b\src\$rel", "$b\export", "$b\archive\$new", "$b\raw\$new", "$b\out" | Out-Null

Copy-Item "$root\work\action\$rel\ma_corpo_katana_action_combat.anims" "$b\src\$rel\"
$env:MeshExportArgs__withMaterials = 'false'
& "$wk\WolvenKit.CLI.exe" export "$b\src" -o "$b\export" -gp $game 2>&1 | Select-String 'Error'
$glb = (Get-ChildItem "$b\export" -Recurse -Filter 'ma_corpo_katana_action_combat.anims.glb').FullName
Copy-Item "$b\src\$rel\ma_corpo_katana_action_combat.anims" "$b\archive\$new\ma_katana_test_action.anims"
python -I src\hkx_retarget.py $glb "$b\raw\$new\ma_katana_test_action.anims.glb" "$root\work\skyrim\skeleton.hkx" "$root\work\skyrim\map.json" stamp=1.02

cmd /c "`"$wk\OarWkHost.exe`" `"$game`" `"$b\raw`" `"$b\archive`" Anims 2>&1" | Select-String 'Error|Imported'
& "$wk\WolvenKit.CLI.exe" pack "$b\archive" -o "$b\out" 2>&1 | Select-String 'Error|Finished'
Get-ChildItem "$b\archive\$new", "$b\out" | ForEach-Object { '{0,10}  {1}' -f $_.Length, $_.Name }
if ($NoInstall) { return }

$dev = "$mods\Kinetic Override - Test Window (dev)"
New-Item -ItemType Directory -Force "$dev\archive\pc\mod", "$dev\r6\tweaks\KineticOverride" | Out-Null
Copy-Item "$b\out\archive.archive" "$dev\archive\pc\mod\KatanaTest.archive" -Force
& "$root\packtool\Expand-Pack.ps1" -In "$b\KatanaTest.xl.src" -Out "$dev\archive\pc\mod\KatanaTest.xl"
Copy-Item "$b\KatanaTest.yaml" "$dev\r6\tweaks\KineticOverride\KatanaTest.yaml" -Force
'installed ' + (Get-Date -Format 'h:mm:ss tt')
