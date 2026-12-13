# Offline hunt for where ambient crowd NPCs get their entity data.
$ErrorActionPreference = 'Continue'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$cli  = "$root\tools\WolvenKit.Console\WolvenKit.CLI.exe"
$game = 'D:\SteamLibrary\steamapps\common\Cyberpunk 2077\archive\pc'
Set-Location $root
# 1. extension census of every non-audio, non-language archive
$ext = @{}
foreach ($a in Get-ChildItem "$game\content", "$game\ep1" -Filter *.archive | Where-Object { $_.Name -notmatch 'lang_|audio' }) {
  & $cli archive $a.FullName -l 2>&1 | Where-Object { $_ -match '^(base|ep1|engine)\\' } | ForEach-Object {
    $e = [IO.Path]::GetExtension($_); $k = "$($a.Name) $e"; $ext[$k] = 1 + [int]$ext[$k]
  }
}
$ext.GetEnumerator() | Sort-Object Name | ForEach-Object { '{0,8} {1}' -f $_.Value, $_.Name } | Set-Content work\ext_census.txt
'census done' | Add-Content work\crowd_hunt.log
# 2. the remaining inplace sectors
& $cli unbundle "$game\content\basegame_3_nightcity.archive" -o work\inplace -r '_compiled\\default\\[4-9a-f][0-9a-f]+\.streamingsector_inplace$' 2>&1 | Select-Object -Last 1 | Add-Content work\crowd_hunt.log
python -I src\inplace_scan.py work\inplace > work\inplace_scan.txt 2>&1
'DONE' | Add-Content work\crowd_hunt.log
