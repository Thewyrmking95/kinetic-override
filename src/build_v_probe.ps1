# Builds two test sets for V from the game's player_locomotion set. V's rig is driven by
# control and IK joints, so editing single body bones (arm, spine, even Hips) is overruled.
# These move EVERY direct child of Root, controls included, in all 89 clips:
#   pwa_probe_sink.anims  : 35 cm down  (installed as a whole-file override, always on)
#   pwa_probe_float.anims : 35 cm up    (installed as the switched set KO_VProbe)
# Output: probes\vbuild\archive\oar_probe\anims\
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$wk   = "$root\tools\WolvenKit.Console"
$game = 'D:\SteamLibrary\steamapps\common\Cyberpunk 2077'
$b    = "$root\probes\vbuild"
Set-Location $root
if (Test-Path $b) { Remove-Item $b -Recurse -Force }
$aAn = "$b\archive\oar_probe\anims"; $rAn = "$b\raw\oar_probe\anims"
New-Item -ItemType Directory -Force $aAn, $rAn | Out-Null
foreach ($v in @(@('sink', 'children:Root@0,-0.35,0'), @('float', 'children:Root@0,0.35,0'))) {
  Copy-Item "$root\work\vanilla\base\animations\player\female\body\player_locomotion.anims" "$aAn\pwa_probe_$($v[0]).anims"
  python -I src\glb_probe_edit.py "$root\work\raw_player\player_locomotion.anims.glb" "$rAn\pwa_probe_$($v[0]).anims.glb" 0 $v[1] | Select-String 'edited translation'
}
cmd /c "`"$wk\OarWkHost.exe`" `"$game`" `"$b\raw`" `"$b\archive`" Anims 2>&1" | Select-String 'Error|Imported'
Get-ChildItem $aAn | ForEach-Object { '{0,10}  {1}  {2}' -f $_.Length, $_.LastWriteTime, $_.Name }