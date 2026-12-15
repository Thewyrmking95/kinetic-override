# Builds the target group lists in packtool\groups from extracted entity files.
# A group is <category>_<body>, for example citizen_wa: every citizen entity with the
# female average body, base game copy and Phantom Liberty (ep1) copy. The lists hold
# resource paths only, no game data.
# Input: work\allents (base .ent files) and work\ents_ep1 (ep1 .ent files), each
# extracted with their full resource path below the folder.
$ErrorActionPreference = 'Stop'
$root = 'D:\Claude Modding\CP 2077\AnimReplacer'
$out  = "$root\packtool\groups"
# folder below characters\entities -> group category
$categories = [ordered]@{ citizen = 'citizen'; light_crowd = 'crowd'; gang = 'gang'; corpo = 'corpo'; service = 'service' }
# Body codes at the end of entity names. A clip only fits the body it was made for.
$bodies = 'wa', 'ma', 'mb', 'mc', 'mf', 'mm', 'mah', 'mba', 'waf', 'wba'
$groups = @{}
function Add-Path($group, $path) {
    if (-not $groups.ContainsKey($group)) { $groups[$group] = New-Object System.Collections.Generic.List[string] }
    $groups[$group].Add($path)
}
foreach ($src in @(@{ dir = "$root\work\allents"; top = 'base' }, @{ dir = "$root\work\ents_ep1"; top = 'ep1' })) {
    foreach ($folder in $categories.Keys) {
        $dir = Join-Path $src.dir "$($src.top)\characters\entities\$folder"
        if (-not (Test-Path $dir)) { continue }
        foreach ($f in Get-ChildItem $dir -File -Filter *.ent) {
            $name = $f.BaseName
            if ($name -like 'tga_trailer*') { continue }
            $body = ($name -split '_')[-1]
            if ($body -eq 'man') { $body = 'ma' }          # citizen__homeless_man
            if ($bodies -notcontains $body) { continue }   # droids and other one-offs
            $path = "$($src.top)\characters\entities\$folder\$($f.Name)"
            Add-Path "$($categories[$folder])_$body" $path
            Add-Path "npc_$body" $path
        }
    }
}
# V: the four entities tested in game per body (first person, third person, and ep1 copies).
foreach ($body in 'wa', 'ma') {
    Add-Path "player_$body" "base\characters\entities\player\player_${body}_fpp.ent"
    Add-Path "player_$body" "base\characters\entities\player\player_${body}_tpp.ent"
    Add-Path "player_$body" "ep1\characters\entities\player\player_${body}_fpp_ep1.ent"
    Add-Path "player_$body" "ep1\characters\entities\player\player_${body}_tpp_ep1.ent"
}
if (Test-Path $out) { Remove-Item $out -Recurse -Force }
New-Item -ItemType Directory -Force $out | Out-Null
foreach ($g in ($groups.Keys | Sort-Object)) {
    $lines = $groups[$g] | Sort-Object -Unique
    [System.IO.File]::WriteAllLines("$out\$g.txt", [string[]]$lines)
    '{0,-14} {1,4}' -f $g, $lines.Count
}
