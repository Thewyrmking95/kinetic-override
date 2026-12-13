# Builds the Milestone 1 probe mod v3 (plain .archive, no ArchiveXL needed).
# Four test sets per rig, so one game launch answers several questions:
#   priority   1, no switch        : L  = left arm out      -> shows if LOW number wins
#   priority 254, no switch        : R  = right arm out     -> shows if HIGH number wins
#   priority   0, switch OARProbe  : LB = left arm + bent spine
#   priority 255, switch OARProbe  : RB = right arm + bent spine
# NPC entities are flattened copies (no includes), so every target .ent is patched itself.
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$wk   = "$root\tools\WolvenKit.Console"
$cli  = "$wk\WolvenKit.CLI.exe"
$game = 'D:\SteamLibrary\steamapps\common\Cyberpunk 2077'
$b    = "$root\probes\build"
$van  = "$root\work\vanilla"
Set-Location $root

if (Test-Path $b) { Remove-Item $b -Recurse -Force }
$aAn = "$b\archive\oar_probe\anims"; $rAn = "$b\raw\oar_probe\anims"
New-Item -ItemType Directory -Force $aAn, $rAn, "$b\json", "$b\json_in", "$b\out" | Out-Null

$npcAnims = "$van\base\animations\npc\generic_characters\female_average\locomotion\generic_average_female_locomotion.anims"
$plAnims  = "$van\base\animations\player\female\body\player_locomotion.anims"
$npcGlb   = "$root\work\raw\generic_average_female_locomotion.anims.glb"
$plGlb    = "$root\work\raw_player\player_locomotion.anims.glb"
$variants = @{
  'l'  = @('LeftArm:LeftForeArm')
  'r'  = @('RightArm:RightForeArm')
  'lb' = @('LeftArm:LeftForeArm', 'Spine2:Spine3')
  'rb' = @('RightArm:RightForeArm', 'Spine2:Spine3')
}
foreach ($s in @(@('wa', $npcAnims, $npcGlb), @('pwa', $plAnims, $plGlb))) {
  foreach ($v in $variants.Keys) {
    Copy-Item $s[1] "$aAn\$($s[0])_probe_$v.anims"
    $pairs = $variants[$v]
    python -I src\glb_probe_edit.py $s[2] "$rAn\$($s[0])_probe_$v.anims.glb" 80 $pairs | Select-String 'edited'
  }
}
cmd /c "`"$wk\OarWkHost.exe`" `"$game`" `"$b\raw`" `"$b\archive`" Anims 2>&1" | Select-String 'Error|Imported'

function Patch-Ent($rel, $prefix) {
  $name = Split-Path $rel -Leaf
  $dstDir = Join-Path "$b\archive" (Split-Path $rel -Parent)
  New-Item -ItemType Directory -Force $dstDir | Out-Null
  & $cli convert serialize (Join-Path $van $rel) -o "$b\json_in" 2>&1 | Select-String 'Error'
  python -I src\ent_add_sets.py "$b\json_in\$name.json" "$b\json\$name.json" `
    "1|oar_probe\anims\${prefix}_probe_l.anims|" `
    "254|oar_probe\anims\${prefix}_probe_r.anims|" `
    "0|oar_probe\anims\${prefix}_probe_lb.anims|OARProbe" `
    "255|oar_probe\anims\${prefix}_probe_rb.anims|OARProbe" | Out-Null
  & $cli convert deserialize "$b\json\$name.json" -o $dstDir 2>&1 | Select-String 'Error'
}

Patch-Ent 'base\characters\entities\player\player_wa_fpp.ent' 'pwa'
$npcEnts = Get-ChildItem "$van\base\characters\entities" -Recurse -Filter '*_wa.ent' |
  Where-Object { $_.Directory.Name -in 'light_crowd', 'corpo', 'citizen' }
foreach ($e in $npcEnts) { Patch-Ent $e.FullName.Substring($van.Length + 1) 'wa' }
"patched NPC entities: $($npcEnts.Count)"

& $cli pack "$b\archive" -o "$b\out" 2>&1 | Select-String 'Error|Finished'
"files in archive: $((Get-ChildItem "$b\archive" -Recurse -File).Count)"
Get-ChildItem "$b\out" | ForEach-Object { '{0,10}  {1}' -f $_.Length, $_.Name }
