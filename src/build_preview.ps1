# Blender preview of the katana test clips: game clip, first conversion, current conversion, side by side
# on the game's body mesh. LOCAL ONLY (game mesh and converted clips never leave the PC).
param([switch]$Open)
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$bl   = 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe'
$w    = "$root\work\blender"
Set-Location $root
$clips = 'melee_combo_01_p1','melee_combo_01_p2','melee_combo_01_p3','melee_combo_01_p3_recover','melee_combo_02_p1','melee_combo_02_p2','melee_combo_02_p3','melee_combo_02_p3_recover','melee_heavy_01_idle_to_attack','melee_heavy_01_hit_to_idle','melee_heavy_02_idle_to_attack','melee_heavy_02_hit_to_idle'
$raw = "$root\work\katana\raw\kinetic_override\katana_test"
$game = (Get-ChildItem "$root\work\katana\export" -Recurse -Filter 'ma_corpo_katana_action_combat.anims.glb').FullName
$env:PYTHONPATH = "$root\src"
python src\glb_trim.py $game "$w\game.glb" @clips
python src\glb_trim.py "$raw\ma_katana_test_action.anims.glb" "$w\old.glb" @clips
python src\glb_trim.py "$raw\ma_katana_test_action_arms.anims.glb" "$w\new.glb" @clips
$ErrorActionPreference = 'Continue'
& $bl -b -P src\blender_preview.py -- "$w\out\base\t0_000_ma_base__full.glb" "$w\rigjson\man_base_deformations.rig.json" "$w\katana_preview.blend" "Game=$w\game.glb" "One hand=$w\old.glb" "Two hands=$w\new.glb" -- @clips 2>&1 | Select-String 'PREVIEW|Error|Traceback|line '
if ($Open) { Start-Process $bl -ArgumentList "`"$w\katana_preview.blend`"", '-P', "`"$root\src\blender_autoplay.py`"" }
