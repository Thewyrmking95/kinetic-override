# First-person katana test: carries a Skyrim first-person pack onto V's own katana set
# (base\animations\weapon\katana\pwa_katana.anims) with src\fp_retarget.py and installs the result
# as a whole-file replacement at the game's own path, in its own archive in the dev test mod.
# LOCAL TEST ONLY: the Skyrim clips are another author's mod and the built set is an edited copy of
# a game file; neither is ever committed or released. Remove KatanaFppTest.archive to undo.
# Needs: work\skyrim\fp\skeleton_1st.hkx (src\bsa_read.py from Skyrim - Animations.bsa),
#        work\skyrim\fp\map.json ({ "idle": [cp clip, hkx], "clips": { cp clip: "hkx[#t0-t1|#hit]" } })
param([switch]$NoInstall)
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$wk   = "$root\tools\WolvenKit.Console"
$game = 'D:\SteamLibrary\steamapps\common\Cyberpunk 2077'
$mod  = 'D:\Modlists\CP 2077 My Modlist\mods\Kinetic Override - Test Window (dev)\archive\pc\mod'
$b    = "$root\work\fpk"
$rel  = 'base\animations\weapon\katana'
Set-Location $root
if (-not $NoInstall -and (Get-Process Cyberpunk2077 -ErrorAction SilentlyContinue)) { throw 'The game is running. Close it first.' }
foreach ($d in 'raw', 'archive', 'out') { if (Test-Path "$b\$d") { Remove-Item "$b\$d" -Recurse -Force } }
New-Item -ItemType Directory -Force "$b\raw\$rel", "$b\archive\$rel", "$b\out" | Out-Null
if (-not (Test-Path "$b\src\$rel\pwa_katana.anims")) {
    & "$wk\WolvenKit.CLI.exe" unbundle "$game\archive\pc\content\basegame_1_engine.archive" -o "$b\src" --regex 'weapon\\katana\\pwa_katana\.anims$' | Out-Null
}
$glb = "$b\export\$rel\pwa_katana.anims.glb"
if (-not (Test-Path $glb)) {
    $env:MeshExportArgs__withMaterials = 'false'
    & "$wk\WolvenKit.CLI.exe" export "$b\src" -o "$b\export" -gp $game 2>&1 | Select-String 'Error'
}
Copy-Item "$b\src\$rel\pwa_katana.anims" "$b\archive\$rel\"
$ErrorActionPreference = 'Continue'
cmd /c "python -I src\fp_retarget.py `"$glb`" `"$b\raw\$rel\pwa_katana.anims.glb`" work\skyrim\fp\skeleton_1st.hkx work\skyrim\fp\map.json 2>&1"
cmd /c "`"$wk\OarWkHost.exe`" `"$game`" `"$b\raw`" `"$b\archive`" Anims 2>&1" | Select-String 'Error|Imported'
& "$wk\WolvenKit.CLI.exe" pack "$b\archive" -o "$b\out" 2>&1 | Select-String 'rror|Finished'
$ErrorActionPreference = 'Stop'
$arc = Get-ChildItem "$b\out" -Filter *.archive | Select-Object -First 1
if ($NoInstall) { "built $($arc.FullName)"; return }
Copy-Item $arc.FullName "$mod\KatanaFppTest.archive" -Force
"installed " + (Get-Date -Format 'h:mm:ss tt')
