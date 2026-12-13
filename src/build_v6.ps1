# Probe v6: graded .ent edits (see ent_grade.py). Result is read from the CET log
# (SETS lines list root priorities), nothing to see in game.
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$cli  = "$root\tools\WolvenKit.Console\WolvenKit.CLI.exe"
$van  = "$root\work\allents"; $b = "$root\probes\v6"
Set-Location $root
if (Test-Path $b) { Remove-Item $b -Recurse -Force }
New-Item -ItemType Directory -Force "$b\archive\oar_probe\anims", "$b\json_in", "$b\json", "$b\out" | Out-Null
Copy-Item "$root\probes\build\archive\oar_probe\anims\wa_probe_l.anims" "$b\archive\oar_probe\anims\"
$plan = [ordered]@{
  'citizen__homeless_wa' = 'A'; 'citizen__lowlife_wa' = 'B'; 'citizen__creole_wa' = 'C'
  'citizen__junkie_wa' = 'D'; 'citizen_nonbinary_wa' = 'D'
  'citizen__tenant_wa' = 'E1'; 'citizen__default_wa' = 'E1'
  'citizen__mallrat_wa' = 'E2'; 'citizen__youngster_wa' = 'E2'
}
$dir = 'base\characters\entities\citizen'
New-Item -ItemType Directory -Force "$b\archive\$dir" | Out-Null
foreach ($k in $plan.Keys) {
  & $cli convert serialize "$van\$dir\$k.ent" -o "$b\json_in" 2>&1 | Select-String 'Error'
  python -I src\ent_grade.py "$b\json_in\$k.ent.json" "$b\json\$k.ent.json" $plan[$k]
  & $cli convert deserialize "$b\json\$k.ent.json" -o "$b\archive\$dir" 2>&1 | Select-String 'Error'
  "$k  vanilla $((Get-Item "$van\$dir\$k.ent").Length)  new $((Get-Item "$b\archive\$dir\$k.ent").Length)"
}
& $cli pack "$b\archive" -o "$b\out" 2>&1 | Select-String 'Error|Finished'
Get-ChildItem "$b\out" | ForEach-Object { '{0,10}  {1}' -f $_.Length, $_.Name }
'DONE'
