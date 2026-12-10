# One command, one line per gate. Exit non-zero if any gate fails.
#   (default) the full set: run before every commit and package.
#   -Fast     unit tests, apworld tests and the static checks; skips mod-build, native-tests and release-package. For iterating.
param([string]$Mcc = 'D:\Games\steamapps\common\Halo The Master Chief Collection', [switch]$Fast)
$root = Split-Path $PSScriptRoot -Parent
$fail = 0
function Gate($name, [scriptblock]$cmd) {
    $global:LASTEXITCODE = 1   # a gate that never sets an exit code counts as FAIL (QA minor 1)
    try {
        $out = & $cmd 2>&1 | Out-String
        $ok = $LASTEXITCODE -eq 0
    } catch {
        $out = $_.ToString(); $ok = $false
    }
    $last = ($out.Trim() -split "`n")[-1]
    "{0,-6} {1,-20} {2}" -f ($(if ($ok) {'PASS'} else {'FAIL'}), $name, $last.Trim())
    if (-not $ok) { $script:fail++ }
}
# Generated files: each generator re-derives its output and compares (--check). One gate, the line names the stale ones.
$generated = @(
    @('apworld-killdata',  'h1\gen_apworld_kills.py',    "$root\data\h1\kill_catalog.json", "$root\data\h1\kill_basis.json", "$root\mcc-ap\apworld\halo_mcc\data\halo_ce_kill_data.py"),
    @('kill-basis',        'h1\kill_basis.py',           "$root\data\h1\telemetry", "$root\data\h1\variant_teams.json", "$root\data\h1\kill_basis.json"),
    @('h2-missions',       'h2\gen_apworld_missions.py', "$root\data\halo2\missions.json", "$root\mcc-ap\apworld\halo_mcc\data\halo2_location_data.py"),
    @('h3-missions',       'h3\gen_apworld_missions.py', "$root\data\halo3\missions.json", "$root\mcc-ap\apworld\halo_mcc\data\halo3_location_data.py"),
    @('odst-missions',     'odst\gen_apworld_missions.py', "$root\data\odst\missions.json", "$root\mcc-ap\apworld\halo_mcc\data\halo3odst_location_data.py"),
    @('reach-missions',    'reach\gen_apworld_missions.py', "$root\data\reach\missions.json", "$root\mcc-ap\apworld\halo_mcc\data\haloreach_location_data.py"),
    @('reach-skulls',      'reach\build_skulls.py',    "$root\data\reach\skulls.json"),
    @('apworld-reachskulls', 'reach\gen_apworld_skulls.py', "$root\data\reach\skulls.json", "$root\mcc-ap\apworld\halo_mcc\data\reach_skull_data.py"),
    @('shared-reachskulls', 'reach\gen_shared_skulls.py', "$root\data\reach\skulls.json", "$root\mcc-ap\HaloAP_Shared\shared\reach_skull_map.h"),
    @('h2-skulls',         'h2\build_skulls.py',        "$root\data\halo2\missions.json", "$root\data\halo2\skulls.json"),
    @('apworld-h2skulls',  'h2\gen_apworld_skulls.py',   "$root\data\halo2\skulls.json", "$root\mcc-ap\apworld\halo_mcc\data\halo2_skull_data.py"),
    @('launcher-h2skulls', 'h2\gen_launcher_skulls.py',  "$root\data\halo2\skulls.json", "$root\mcc-ap\HaloAP_launcher\Data\h2_skull_map.h"),
    @('launcher-killmap',  'h1\gen_launcher_kills.py',   "$root\data\h1\kill_catalog.json", "$root\data\h1\variants.json", "$root\data\h1\variant_teams.json", "$root\data\h1\kill_basis.json", "$root\mcc-ap\HaloAP_launcher\Data\kill_map.h"),
    @('launcher-h2map',    'h2\gen_launcher_missions.py', "$root\data\halo2\missions.json", "$root\mcc-ap\HaloAP_launcher\Data\h2_map.h"),
    @('shared-h3map',      'h3\gen_shared_missions.py', "$root\data\halo3\missions.json", "$root\mcc-ap\HaloAP_Shared\shared\h3_map.h"),
    @('shared-reachmap',   'reach\gen_shared_missions.py', "$root\data\reach\missions.json", "$root\mcc-ap\HaloAP_Shared\shared\reach_map.h"),
    @('shared-odstmap',    'odst\gen_shared_missions.py', "$root\data\odst\missions.json", "$root\mcc-ap\HaloAP_Shared\shared\odst_map.h"),
    @('apworld-h3kills',   'h3\gen_apworld_kills.py',   "$root\data\halo3\kill_catalog.json", "$root\mcc-ap\apworld\halo_mcc\data\halo3_location_data.py", "$root\mcc-ap\apworld\halo_mcc\data\halo3_kill_data.py"),
    @('launcher-h3killmap', 'h3\gen_launcher_kills.py',  "$root\data\halo3\kill_catalog.json", "$root\mcc-ap\HaloAP_launcher\Data\h3_kill_map.h"),
    @('shared-h3hostile',  'h3\gen_shared_hostile.py',  "$root\data\halo3\actors.json", "$root\data\halo3\missions.json", "$root\mcc-ap\HaloAP_Shared\shared\h3_hostile.h"),
    @('apworld-reachkills', 'reach\gen_apworld_kills.py', "$root\data\reach\kill_catalog.json", "$root\mcc-ap\apworld\halo_mcc\data\haloreach_location_data.py", "$root\mcc-ap\apworld\halo_mcc\data\haloreach_kill_data.py", "$root\data\reach\kill_basis.json"),
    @('launcher-reachkillmap', 'reach\gen_launcher_kills.py', "$root\data\reach\kill_catalog.json", "$root\mcc-ap\HaloAP_launcher\Data\reach_kill_map.h", "$root\data\reach\kill_basis.json"),
    @('shared-reachhostile', 'reach\gen_shared_hostile.py', "$root\data\reach\actors.json", "$root\data\reach\missions.json", "$root\mcc-ap\HaloAP_Shared\shared\reach_hostile.h"),
    @('reach-actors',      'reach\enum_actors.py',      "$Mcc\haloreach\maps", "$root\data\reach\actors.json"),
    @('reach-missions-data', 'reach\build_missions.py', $Mcc, "$root\data\reach\missions.json"))

Gate 'unit-tests'        { python -I -W error::SyntaxWarning -m unittest discover -s "$root\tests" -q }
Gate 'build-fingerprint' { python -I "$root\tools\shared\build_fingerprint.py" $Mcc "$root\data\build_fingerprint.json" }
Gate 'hook-symbols'      { python -I "$root\tools\shared\check_hooks.py" "$root\mcc-ap" $Mcc }
Gate 'hook-callers'      {
    # every direct caller of a hooked function (game DLLs and the MCC exe) must not keep a live value in a volatile register across the call (Reach game_won crash, reach-crash-audit.md); the script prints SKIP itself when MCC is not installed
    python -I "$root\tools\shared\check_hook_callers.py" "$root\mcc-ap" $Mcc
}
Gate 'hardcoded-offsets' { python -I "$root\tools\shared\check_hardcoded_offsets.py" "$root\mcc-ap" "$root\data\hardcoded_offsets.json" $Mcc }
Gate 'effect-commands'   { python -I "$root\tools\h1\check_effect_commands.py" "$root\mcc-ap\HaloAP_DLL\hooks\effect_table.h" "$Mcc\halo1\halo1.dll" "$root\data\h1\effect_commands.json" }
Gate 'h2-effect-commands' { python -I "$root\tools\h2\check_effect_commands.py" "$root\mcc-ap\HaloAP_DLL\hooks\effect_table.h" "$Mcc\halo2\halo2.dll" "$root\data\halo2\effect_commands.json" }
Gate 'reach-effect-commands' { python -I "$root\tools\reach\check_effect_commands.py" "$root\mcc-ap\HaloAP_DLL\hooks\effect_table.h" "$Mcc\haloreach\haloreach.dll" "$root\data\reach\effect_commands.json" }
Gate 'deathlink-commands' { python -I "$root\tools\shared\check_deathlink_commands.py" "$root\mcc-ap\HaloAP_DLL\hooks\deathlink_logic.h" $Mcc "$root\data\deathlink_commands.json" }
Gate 'effect-natives'   { python -I "$root\tools\h1\check_effect_natives.py" "$root\mcc-ap\HaloAP_DLL\hooks\effect_native.cpp" "$Mcc\halo1\halo1.dll" "$root\data\h1\effect_natives.json" }
Gate 'h1-catalog'        { python -I "$root\tools\shared\check_catalog.py" "$root\tools\h1" "$root\data\h1\actors.json" "$root\data\h1\kill_catalog.json" }
Gate 'h3-catalog'        { python -I "$root\tools\shared\check_catalog.py" "$root\tools\h3" "$root\data\halo3\actors.json" "$root\data\halo3\kill_catalog.json" }
Gate 'reach-catalog'     { python -I "$root\tools\shared\check_catalog.py" "$root\tools\reach" "$root\data\reach\actors.json" "$root\data\reach\kill_catalog.json" }
Gate 'generated'         {
    $stale = @()
    foreach ($g in $generated) {
        python -I "$root\tools\$($g[1])" @($g[2..($g.Count - 1)]) --check | Out-Null
        if ($LASTEXITCODE -ne 0) { $stale += $g[0] }
    }
    if ($stale) { "stale: $($stale -join ', ')"; python -I -c 'import sys; sys.exit(1)' }
    else { "$($generated.Count) generated files up to date"; python -I -c 'pass' }
}
if (-not $Fast) {
    if (Test-Path "$root\dist\HaloAP-release") {
        Gate 'release-package'   { python -I "$root\tools\release_pack.py" check "$root\dist\HaloAP-release" }
    } else {
        "SKIP   release-package      dist/HaloAP-release not built (tools/package-release.ps1)"
    }
    Gate 'mod-build'      { powershell -NoProfile -File "$root\tools\build-mod.ps1" }
    Gate 'native-tests'   { powershell -NoProfile -File "$root\tools\build-native-tests.ps1" }
} else {
    "SKIP   mod-build, native-tests, release-package   -Fast"
}
if (Test-Path "$root\.toolchain\ap-run\worlds\halo_mcc") {
    Gate 'apworld-tests' { powershell -NoProfile -File "$root\tools\run-ap-tests.ps1" }
} else {
    "SKIP   apworld-tests        .toolchain/ap-run not set up (docs/TOOLCHAIN.md)"
}
exit $fail
