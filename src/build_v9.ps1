# Probe v9: ambient crowds spawn from the Phantom Liberty copies
# (ep1\characters\entities\citizen\citizen__ep1_*.ent), not the base ones.
# Patch every ep1 citizen *_wa.ent with one ungated set at priority 78 (arm out)
# and one gated set at priority 60 (switch OARProbe, other arm + bent spine).
# Keeps the three base entities of v8 for the CET spawn buttons.
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$cli  = "$root\tools\WolvenKit.Console\WolvenKit.CLI.exe"
$b = "$root\probes\v9"; $src = "$root\work\ents_ep1"
Set-Location $root
if (Test-Path $b) { Remove-Item $b -Recurse -Force }
New-Item -ItemType Directory -Force "$b\json_in", "$b\json", "$b\out" | Out-Null
Copy-Item "$root\probes\v8\archive" "$b\archive" -Recurse
$d = 'ep1\characters\entities\citizen'
New-Item -ItemType Directory -Force "$b\archive\$d" | Out-Null
$P = 'oar_probe\anims\wa_probe_'
$n = 0
foreach ($e in Get-ChildItem "$src\$d" -Filter '*_wa.ent') {
  & $cli convert serialize $e.FullName -o "$b\json_in" 2>&1 | Select-String 'Error'
  python -I src\ent_add_sets.py "$b\json_in\$($e.Name).json" "$b\json\$($e.Name).json" "78|${P}l.anims|" "60|${P}rb.anims|OARProbe" | Out-Null
  & $cli convert deserialize "$b\json\$($e.Name).json" -o "$b\archive\$d" 2>&1 | Select-String 'Error'
  if (Test-Path "$b\archive\$d\$($e.Name)") { $n++ } else { "MISSING $($e.Name)" }
}
"patched ep1 citizen entities: $n"
& $cli pack "$b\archive" -o "$b\out" 2>&1 | Select-String 'Error|Finished'
Get-ChildItem "$b\out" | ForEach-Object { '{0,10}  {1}' -f $_.Length, $_.Name }
'DONE'
