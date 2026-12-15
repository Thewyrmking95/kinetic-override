# Builds the test set for V: a copy of the game's player_locomotion set with the Hips
# lowered by 35 cm in every clip. V's rig is IK driven, so rotating arm or spine bones
# (the NPC probe edit) changes nothing visible; moving the Hips moves the whole body
# and the first-person camera with it.
# Output: probes\vbuild\archive\oar_probe\anims\pwa_probe_low.anims
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$wk   = "$root\tools\WolvenKit.Console"
$game = 'D:\SteamLibrary\steamapps\common\Cyberpunk 2077'
$b    = "$root\probes\vbuild"
Set-Location $root
if (Test-Path $b) { Remove-Item $b -Recurse -Force }
$aAn = "$b\archive\oar_probe\anims"; $rAn = "$b\raw\oar_probe\anims"
New-Item -ItemType Directory -Force $aAn, $rAn | Out-Null
Copy-Item "$root\work\vanilla\base\animations\player\female\body\player_locomotion.anims" "$aAn\pwa_probe_low.anims"
python -I src\glb_probe_edit.py "$root\work\raw_player\player_locomotion.anims.glb" "$rAn\pwa_probe_low.anims.glb" 0 'Hips@0,-0.35,0' | Select-String 'edited'
cmd /c "`"$wk\OarWkHost.exe`" `"$game`" `"$b\raw`" `"$b\archive`" Anims 2>&1" | Select-String 'Error|Imported'
Get-ChildItem $aAn | ForEach-Object { '{0,10}  {1}  {2}' -f $_.Length, $_.LastWriteTime, $_.Name }
