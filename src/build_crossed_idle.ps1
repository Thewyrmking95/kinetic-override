# Crossed-arms idle test for V (body-physics test): V eases into the game's own photo mode pose
# photomode__v_female__natural__stand__6 after standing still (wait/ease/hold in work\crossed\map.json),
# built with src\tp_from_npc.py onto fpp_idle_stand of V's locomotion set, switched on in third person
# (KO_CrossedIdle). LOCAL TEST: an edited copy of a game file; not committed or released.
param([switch]$NoInstall)
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$wk   = "$root\tools\WolvenKit.Console"
$game = 'D:\SteamLibrary\steamapps\common\Cyberpunk 2077'
$dev  = 'D:\Modlists\CP 2077 My Modlist\mods\Kinetic Override - Test Window (dev)'
$b    = "$root\work\crossed"
$rel  = 'kinetic_override\crossed_idle'
$loco = "$root\work\tmp\loco"
$pm   = "$root\work\tmp\pm"
Set-Location $root
if (-not $NoInstall -and (Get-Process Cyberpunk2077 -ErrorAction SilentlyContinue)) { throw 'The game is running. Close it first.' }
foreach ($d in 'raw', 'archive', 'out') { if (Test-Path "$b\$d") { Remove-Item "$b\$d" -Recurse -Force } }
New-Item -ItemType Directory -Force "$b\raw\$rel", "$b\archive\$rel", "$b\out" | Out-Null
if (-not (Test-Path "$loco\exp\base\animations\player\female\body\player_locomotion.anims.glb")) {
    & "$wk\WolvenKit.CLI.exe" unbundle "$game\archive\pc\content" -o "$loco\src" --regex 'player\\female\\body\\player_locomotion\.anims$' | Out-Null
    & "$wk\WolvenKit.CLI.exe" export "$loco\src" -o "$loco\exp" -gp $game 2>&1 | Select-String 'Error'
}
if (-not (Test-Path "$pm\exp\base\animations\ui\photomode\photomode__v_female__natural.anims.glb")) {
    & "$wk\WolvenKit.CLI.exe" unbundle "$game\archive\pc\content" -o "$pm\src" --regex 'photomode\\photomode__v_female__natural\.anims$' | Out-Null
    & "$wk\WolvenKit.CLI.exe" export "$pm\src" -o "$pm\exp" -gp $game 2>&1 | Select-String 'Error'
}
Copy-Item "$loco\src\base\animations\player\female\body\player_locomotion.anims" "$b\archive\$rel\player_crossed.anims"
$ErrorActionPreference = 'Continue'
cmd /c "python -I src\tp_from_npc.py `"$loco\exp\base\animations\player\female\body\player_locomotion.anims.glb`" `"$pm\exp\base\animations\ui\photomode\photomode__v_female__natural.anims.glb`" `"$b\map.json`" `"$b\raw\$rel\player_crossed.anims.glb`" 2>&1"
if ($LASTEXITCODE) { throw 'tp_from_npc failed' }
cmd /c "`"$wk\OarWkHost.exe`" `"$game`" `"$b\raw`" `"$b\archive`" Anims 2>&1" | Select-String 'Error|Imported'
& "$wk\WolvenKit.CLI.exe" pack "$b\archive" -o "$b\out" 2>&1 | Select-String 'rror|Finished'
$ErrorActionPreference = 'Stop'
$arc = Get-ChildItem "$b\out" -Filter *.archive | Select-Object -First 1
if ($NoInstall) { "built $($arc.FullName)"; return }
Copy-Item $arc.FullName "$dev\archive\pc\mod\CrossedIdleTest.archive" -Force
Copy-Item "$b\CrossedIdleTest.xl" "$dev\archive\pc\mod\CrossedIdleTest.xl" -Force
Copy-Item "$b\CrossedIdleTest.yaml" "$dev\r6\tweaks\KineticOverride\CrossedIdleTest.yaml" -Force
"installed " + (Get-Date -Format 'h:mm:ss tt')
