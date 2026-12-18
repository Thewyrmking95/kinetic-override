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
# three builds of the same clips, to tell faults apart in game:
#   (main)  weapon bone of the left hand follows the sword     _old  as first built     _arms  arms left as the game has them
# 3:25 AM 12-15 bisect: the stretch survives every arm fix, so test the pipeline itself.
#   (main)  two-handed conversion, clip times stretched 2 % (the stamp for the animation log)
#   _old    ROUND TRIP: the game's own clips exported and imported again, nothing changed
#   _arms   NO STAMP: the same conversion as main with the clip times left alone
# RESULT 3:30 AM 12-15 (in game): only the stamped set stretched. Keys later than the clip's own end
# make the game yank the left arm at every clip boundary. NEVER stretch clip times (no stamp).
#   (main)  two-handed conversion     _old  round trip control     _arms  one-handed conversion (as in Skyrim)
# In-game verdict 3:58 AM 12-15: one-handed looks better, so it is the main set (the one fights use).
$variants = @{ '' = @('weapon=follow', 'lengths=on'); '_old' = $null; '_arms' = @('weapon=follow'); '_move' = @('weapon=follow', 'lengths=on') }
# _move: the pack's own forward steps as root motion (map_move.json, "motion": 1.0); main stays on the spot
foreach ($v in $variants.Keys) {
    Copy-Item "$b\src\$rel\ma_corpo_katana_action_combat.anims" "$b\archive\$new\ma_katana_test_action$v.anims"
    if ($null -eq $variants[$v]) { Copy-Item $glb "$b\raw\$new\ma_katana_test_action$v.anims.glb"; continue }
    $va = $variants[$v]; $map = if ($v -eq '_move') { "$root\work\skyrim\map_move.json" } else { "$root\work\skyrim\map.json" }
    python -I src\hkx_retarget.py $glb "$b\raw\$new\ma_katana_test_action$v.anims.glb" "$root\work\skyrim\skeleton.hkx" $map @va | Select-String 'combo_01_p|weapon bone|bones written' | Select-Object -First 9
    # clips named under "start" in the map begin with the game's own movement (a parry's blade lock)
    python -I src\keep_start.py "$b\raw\$new\ma_katana_test_action$v.anims.glb" $glb "$b\kept.glb" $map | Select-String 'start for'
    if ($LASTEXITCODE) { throw "start of set '$v'" }
    Move-Item "$b\kept.glb" "$b\raw\$new\ma_katana_test_action$v.anims.glb" -Force
    # standing feet hold still, the forward way goes into the root motion (src\plant_feet.py)
    python -I src\plant_feet.py "$b\raw\$new\ma_katana_test_action$v.anims.glb" "$b\planted.glb" $map $glb | Select-Object -First 4
    # no leg may be thrown out of place on the way (a kick once went 36 cm too high)
    python -I src\check_leg_height.py "$b\raw\$new\ma_katana_test_action$v.anims.glb" "$b\planted.glb" $map | Select-String 'WRONG|thrown'; if ($LASTEXITCODE) { throw "legs of set '$v'" }
    # a small swing of the whole arm where a sword turn cannot keep the blade out of him ("arm_swing" in the map)
    python -I src\swing_arm.py "$b\planted.glb" "$b\planted.glb" $map; if ($LASTEXITCODE) { throw "arm of set '$v'" }
    # small turns of the sword where the blade would cut through him ("sword_turn" in the map)
    python -I src\turn_sword.py "$b\planted.glb" "$b\planted.glb" $map; if ($LASTEXITCODE) { throw "sword of set '$v'" }
    # upper arms that are wrung (an odd elbow): listed, the build goes on
    python -I src\check_arms.py "$b\planted.glb" $glb $map | Select-String 'WRONG|wrung'
    Move-Item "$b\planted.glb" "$b\raw\$new\ma_katana_test_action$v.anims.glb" -Force
}

cmd /c "`"$wk\OarWkHost.exe`" `"$game`" `"$b\raw`" `"$b\archive`" Anims 2>&1" | Select-String 'Error|Imported'
# The import leaves the game's own root motion in the file (motionExtraction, what really moves the NPC):
# write it again from the converted clips, or he lunges like the original clip under feet that stand still.
if (Test-Path "$b\motion") { Remove-Item "$b\motion" -Recurse -Force }
New-Item -ItemType Directory -Force "$b\motion\in", "$b\motion\json", "$b\motion\new", "$b\motion\out" | Out-Null
foreach ($v in $variants.Keys) { if ($variants[$v]) { Copy-Item "$b\archive\$new\ma_katana_test_action$v.anims" "$b\motion\in\" } }
& "$wk\WolvenKit.CLI.exe" convert serialize "$b\motion\in" -o "$b\motion\json" 2>&1 | Select-String 'rror'
foreach ($v in $variants.Keys) {
    if ($null -eq $variants[$v]) { continue }
    $n = "ma_katana_test_action$v.anims"; $js = (Get-ChildItem "$b\motion\json" -Recurse -Filter "$n.json").FullName
    python -I src\set_root_motion.py $js "$b\motion\new\$n.json" "$b\raw\$new\$n.glb" $(if ($v -eq '_move') { "$root\work\skyrim\map_move.json" } else { "$root\work\skyrim\map.json" })
    if ($LASTEXITCODE) { throw "root motion of $n" }
}
& "$wk\WolvenKit.CLI.exe" convert deserialize "$b\motion\new" -o "$b\motion\out" 2>&1 | Select-String 'rror'
$made = @(Get-ChildItem "$b\motion\out" -Recurse -Filter *.anims)
if ($made.Count -ne 3) { throw "root motion: $($made.Count) of 3 files written back" }
$made | ForEach-Object { Copy-Item $_.FullName "$b\archive\$new\" -Force }
# stage workspots: play one clip on demand (converted set and the game's own, side by side)
$ws = "$root\work\ws"
New-Item -ItemType Directory -Force "$ws\gen", "$b\archive\kinetic_override\stage" | Out-Null
$clips = (python -c "import json;print(' '.join(json.load(open(r'work\skyrim\map.json'))['clips']))").Split(' ') | Where-Object { $_ -ne 'idle_combat' }
Remove-Item "$ws\gen\*.json" -Force -ErrorAction SilentlyContinue
$stages = @{ 'ours' = "$new\ma_katana_test_action.anims"; 'old' = "$new\ma_katana_test_action_old.anims"
             'arms' = "$new\ma_katana_test_action_arms.anims"; 'game' = "$rel\ma_corpo_katana_action_combat.anims" }
foreach ($s in $stages.Keys) {
    # the idle is also a sequence of its own, so the window can send the NPC back to it after a clip
    python -I src\make_workspot.py "$ws\template.workspot.json" "$ws\gen\ko_stage_$s.workspot.json" $stages[$s] idle_combat @clips idle_combat
    python -I src\make_stage_ent.py "$ws\template.ent.json" "$ws\gen\ko_stage_$s.ent.json" "kinetic_override\stage\ko_stage_$s.workspot"
    # whole combos as one sequence each: the game moves from part to part itself, no timers from the window
    python -I src\make_workspot.py "$ws\template.workspot.json" "$ws\gen\ko_stage_${s}_c.workspot.json" $stages[$s] idle_combat 'melee_combo_01_p1+melee_combo_01_p2+melee_combo_01_p3+melee_combo_01_p3_recover' 'melee_combo_02_p1+melee_combo_02_p2+melee_combo_02_p3+melee_combo_02_p3_recover' 'melee_combo_close_01_p1+melee_combo_close_01_p2+melee_combo_close_01_p3+melee_combo_close_01_p3_recover' 'melee_heavy_01_idle_to_attack+melee_heavy_01_hit_to_idle' 'melee_heavy_02_idle_to_attack+melee_heavy_02_hit_to_idle' idle_combat
    python -I src\make_stage_ent.py "$ws\template.ent.json" "$ws\gen\ko_stage_${s}_c.ent.json" "kinetic_override\stage\ko_stage_${s}_c.workspot"
}
# one start of WolvenKit for all files: a start costs more than the conversion
& "$wk\WolvenKit.CLI.exe" convert deserialize "$ws\gen" -o "$b\archive\kinetic_override\stage" 2>&1 | Select-String 'rror'
$want = @(Get-ChildItem "$ws\gen" -Filter *.json).Count; $got = @(Get-ChildItem "$b\archive\kinetic_override\stage" -Recurse -File).Count
if ($got -ne $want) { throw "stage files: $got of $want converted" }
& "$wk\WolvenKit.CLI.exe" pack "$b\archive" -o "$b\out" 2>&1 | Select-String 'Error|Finished'
Get-ChildItem "$b\archive\$new", "$b\out" | ForEach-Object { '{0,10}  {1}' -f $_.Length, $_.Name }
if ($NoInstall) { return }

$dev = "$mods\Kinetic Override - Test Window (dev)"
New-Item -ItemType Directory -Force "$dev\archive\pc\mod", "$dev\r6\tweaks\KineticOverride" | Out-Null
Copy-Item "$b\out\archive.archive" "$dev\archive\pc\mod\KatanaTest.archive" -Force
& "$root\packtool\Expand-Pack.ps1" -In "$b\KatanaTest.xl.src" -Out "$dev\archive\pc\mod\KatanaTest.xl"
Copy-Item "$b\KatanaTest.yaml" "$dev\r6\tweaks\KineticOverride\KatanaTest.yaml" -Force
'installed ' + (Get-Date -Format 'h:mm:ss tt')
