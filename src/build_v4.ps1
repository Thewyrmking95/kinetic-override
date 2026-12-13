# Probe v4. The control showed whole-file swaps of the 23 female walk sets are visible.
# So v4 adds edited COPIES of those same sets as new entries next to the vanilla entry,
# with the same switches, one priority step either side:
#   priority-1 -> oar_probe\anims\n\<set>  (head bent forward)
#   priority+1 -> oar_probe\anims\a\<set>  (left arm out)
# Keeps the v3 entries too. Needs probes\control (build_control.ps1) and probes\build (build_probe.ps1).
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$wk   = "$root\tools\WolvenKit.Console"
$cli  = "$wk\WolvenKit.CLI.exe"
$game = 'D:\SteamLibrary\steamapps\common\Cyberpunk 2077'
$c = "$root\probes\control"; $b3 = "$root\probes\build"; $b = "$root\probes\v4"
Set-Location $root
if (Test-Path $b) { Remove-Item $b -Recurse -Force }
$nDir = "$b\archive\oar_probe\anims\n"; $aDir = "$b\archive\oar_probe\anims\a"; $aRaw = "$b\raw\oar_probe\anims\a"
New-Item -ItemType Directory -Force $nDir, $aDir, $aRaw, "$b\json", "$b\out" | Out-Null

$list = @()
foreach ($f in Get-ChildItem "$c\archive" -Recurse -Filter '*.anims') {
  $rel = $f.FullName.Substring("$c\archive".Length + 1)
  $list += $rel
  Copy-Item $f.FullName "$nDir\$($f.Name)"
  Copy-Item $f.FullName "$aDir\$($f.Name)"
  $glb = Get-ChildItem (Split-Path (Join-Path "$c\export" $rel)) -Filter "$($f.BaseName)*.glb" | Select-Object -First 1
  python -I src\glb_probe_edit.py $glb.FullName "$aRaw\$($f.Name).glb" 80 LeftArm:LeftForeArm | Select-String 'edited'
}
$list | Set-Content "$b\sets.txt" -Encoding utf8
"sets: $($list.Count)"
cmd /c "`"$wk\OarWkHost.exe`" `"$game`" `"$b\raw`" `"$b\archive`" Anims 2>&1" | Select-String 'Error|Imported'

Copy-Item "$b3\archive\oar_probe\anims\*.anims" "$b\archive\oar_probe\anims\"
foreach ($e in Get-ChildItem "$b3\archive\base" -Recurse -Filter '*.ent') {
  $rel = $e.FullName.Substring("$b3\archive".Length + 1)
  $dstDir = Join-Path "$b\archive" (Split-Path $rel -Parent)
  New-Item -ItemType Directory -Force $dstDir | Out-Null
  $r = python -I src\ent_add_siblings.py "$b3\json\$($e.Name).json" "$b\json\$($e.Name).json" "$b\sets.txt" 'oar_probe\anims\n' 'oar_probe\anims\a'
  "$($e.Name): $r"
  & $cli convert deserialize "$b\json\$($e.Name).json" -o $dstDir 2>&1 | Select-String 'Error'
}
& $cli pack "$b\archive" -o "$b\out" 2>&1 | Select-String 'Error|Finished'
"files in archive: $((Get-ChildItem "$b\archive" -Recurse -File).Count)"
Get-ChildItem "$b\out" | ForEach-Object { '{0,10}  {1}' -f $_.Length, $_.Name }
'DONE'
