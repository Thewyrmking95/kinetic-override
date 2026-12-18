# Third-person katana test: carries the Tyger katana NPC set (work\katana, set A) onto V's whole body
# with src\tp_from_npc.py and installs it as a switched set (KO_KatanaTPP, on in third person) in its
# own archive in the dev test mod. First person keeps KatanaFppTest.archive.
# LOCAL TEST ONLY: built from another author's Skyrim clips and an edited copy of a game file; never
# committed or released. Remove KatanaTppTest.archive / .xl / .yaml to undo.
# Needs: work\katana\raw\kinetic_override\katana_test\ma_katana_test_action.anims.glb (build_katana.ps1),
#        work\fpk\export\...\pwa_katana.anims.glb and work\fpk\src (build_fp_katana.ps1), work\skyrim\tp\map.json
param([switch]$NoInstall)
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$wk   = "$root\tools\WolvenKit.Console"
$game = 'D:\SteamLibrary\steamapps\common\Cyberpunk 2077'
$dev  = 'D:\Modlists\CP 2077 My Modlist\mods\Kinetic Override - Test Window (dev)'
$b    = "$root\work\tpk"
$rel  = 'kinetic_override\katana_test'
Set-Location $root
if (-not $NoInstall -and (Get-Process Cyberpunk2077 -ErrorAction SilentlyContinue)) { throw 'The game is running. Close it first.' }
foreach ($d in 'raw', 'archive', 'out') { if (Test-Path "$b\$d") { Remove-Item "$b\$d" -Recurse -Force } }
New-Item -ItemType Directory -Force "$b\raw\$rel", "$b\archive\$rel", "$b\out" | Out-Null
Copy-Item "$root\work\fpk\src\base\animations\weapon\katana\pwa_katana.anims" "$b\archive\$rel\pwa_katana_tpp.anims"
$ErrorActionPreference = 'Continue'
cmd /c "python -I src\tp_from_npc.py work\fpk\export\base\animations\weapon\katana\pwa_katana.anims.glb work\katana\raw\kinetic_override\katana_test\ma_katana_test_action.anims.glb work\skyrim\tp\map.json `"$b\raw\$rel\pwa_katana_tpp.anims.glb`" 2>&1"
if ($LASTEXITCODE) { throw 'tp_from_npc failed' }
cmd /c "`"$wk\OarWkHost.exe`" `"$game`" `"$b\raw`" `"$b\archive`" Anims 2>&1" | Select-String 'Error|Imported'
& "$wk\WolvenKit.CLI.exe" pack "$b\archive" -o "$b\out" 2>&1 | Select-String 'rror|Finished'
$ErrorActionPreference = 'Stop'
$arc = Get-ChildItem "$b\out" -Filter *.archive | Select-Object -First 1
if ($NoInstall) { "built $($arc.FullName)"; return }
Copy-Item $arc.FullName "$dev\archive\pc\mod\KatanaTppTest.archive" -Force
Copy-Item "$root\work\tpk\KatanaTppTest.xl" "$dev\archive\pc\mod\KatanaTppTest.xl" -Force
Copy-Item "$root\work\tpk\KatanaTppTest.yaml" "$dev\r6\tweaks\KineticOverride\KatanaTppTest.yaml" -Force
"installed " + (Get-Date -Format 'h:mm:ss tt')
