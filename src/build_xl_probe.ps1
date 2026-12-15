# Milestone 2, step 1: ArchiveXL probe. The archive holds ONLY animation sets at new
# paths; probes\archivexl\KineticOverrideProbe.xl tells ArchiveXL which entities get them.
# Needs the edited probe sets from build_probe.ps1 (probes\build\archive\oar_probe\anims).
# Installs into the MO2 mod folder given by $mod.
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$cli  = "$root\tools\WolvenKit.Console\WolvenKit.CLI.exe"
$mod  = 'D:\Modlists\CP 2077 My Modlist\mods\Kinetic Override - ArchiveXL probe'
$b    = "$root\work\xl_probe"
Set-Location $root
if (Test-Path $b) { Remove-Item $b -Recurse -Force }
$an = "$b\archive\kinetic_override\probe"
New-Item -ItemType Directory -Force $an, "$b\out" | Out-Null
Copy-Item "$root\probes\build\archive\oar_probe\anims\wa_probe_l.anims"  "$an\wa_arm.anims"
Copy-Item "$root\probes\build\archive\oar_probe\anims\wa_probe_lb.anims" "$an\wa_arm_bend.anims"
# V test sets from build_v_probe.ps1: switched "float" set + always-on "sink" override of the vanilla path
Copy-Item "$root\probes\vbuild\archive\oar_probe\anims\pwa_probe_float.anims" "$an\v_wa_float.anims"
$van = "$b\archive\base\animations\player\female\body"; New-Item -ItemType Directory -Force $van | Out-Null
Copy-Item "$root\probes\vbuild\archive\oar_probe\anims\pwa_probe_sink.anims" "$van\player_locomotion.anims"
& $cli pack "$b\archive" -o "$b\out" 2>&1 | Select-String 'Error|Finished'

$am = "$mod\archive\pc\mod"; $cet = "$mod\bin\x64\plugins\cyber_engine_tweaks\mods\oar_probe"
New-Item -ItemType Directory -Force $am, $cet | Out-Null
Copy-Item "$b\out\archive.archive" "$am\KineticOverrideProbe.archive" -Force
Copy-Item "$root\probes\archivexl\KineticOverrideProbe.xl" "$am\KineticOverrideProbe.xl" -Force
Copy-Item "$root\probes\cet\oar_probe\init.lua" "$cet\init.lua" -Force
# condition engine (redscript)
New-Item -ItemType Directory -Force "$mod\r6\scripts" | Out-Null
Copy-Item "$root\mod\r6\scripts\KineticOverride" "$mod\r6\scripts\" -Recurse -Force
# rules (TweakXL)
New-Item -ItemType Directory -Force "$mod\r6\tweaks\KineticOverride" | Out-Null
Copy-Item "$root\probes\archivexl\KineticOverrideProbe.yaml" "$mod\r6\tweaks\KineticOverride\KineticOverrideProbe.yaml" -Force
Get-ChildItem $mod -Recurse -File | ForEach-Object { '{0,10}  {1}' -f $_.Length, $_.FullName.Substring($mod.Length + 1) }
