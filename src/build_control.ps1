# Control for the probe: whole-file replacement of the vanilla relaxed/crowd female
# locomotion sets (the classic method that is known to work), with the neck bent 80 degrees.
# If this shows in game, archive loading and the clip edits are fine.
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$wk   = "$root\tools\WolvenKit.Console"
$cli  = "$wk\WolvenKit.CLI.exe"
$game = 'D:\SteamLibrary\steamapps\common\Cyberpunk 2077'
$c    = "$root\probes\control"
Set-Location $root
if (Test-Path $c) { Remove-Item $c -Recurse -Force }
New-Item -ItemType Directory -Force "$c\archive", "$c\export", "$c\raw", "$c\out" | Out-Null

$rx = 'base\\animations\\npc\\(generic_characters\\female_average\\locomotion\\(crowd\\)?[^\\]*|gameplay\\woman_average\\(gang|corpo)\\unarmed\\wa_(gang|corpo)_unarmed_locomotion_relaxed|main_characters\\hanako\\locomotion\\wa_hanako_unarmed_locomotion_relaxed)\.anims$'
Start-Process -FilePath $cli -ArgumentList @('unbundle', "`"$game\archive\pc\content`"", '-o', "`"$c\archive`"", '-r', "`"$rx`"") -WindowStyle Hidden -Wait -RedirectStandardOutput "$c\unbundle.log"
$files = Get-ChildItem "$c\archive" -Recurse -Filter '*.anims'
"vanilla sets: $($files.Count)"

$env:MeshExportArgs__withMaterials = 'false'
& $cli export "$c\archive" -o "$c\export" -gp $game 2>&1 | Select-String 'Error'
foreach ($g in Get-ChildItem "$c\export" -Recurse -Filter '*.glb') {
  $rel = $g.FullName.Substring("$c\export".Length + 1)
  $dst = Join-Path "$c\raw" $rel
  New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
  python -I src\glb_probe_edit.py $g.FullName $dst 80 Spine3:Neck | Select-String 'edited'
}
cmd /c "`"$wk\OarWkHost.exe`" `"$game`" `"$c\raw`" `"$c\archive`" Anims 2>&1" | Select-String 'Error|Imported'
& $cli pack "$c\archive" -o "$c\out" 2>&1 | Select-String 'Error|Finished'
Get-ChildItem "$c\out" | ForEach-Object { '{0,10}  {1}' -f $_.Length, $_.Name }
