# One command, one line per gate. Exit non-zero if any gate fails.
param([string]$Mcc = 'D:\Games\steamapps\common\Halo The Master Chief Collection')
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
Gate 'unit-tests'        { python -I -W error::SyntaxWarning -m unittest discover -s "$root\tests" -q }
Gate 'build-fingerprint' { python -I "$root\tools\shared\build_fingerprint.py" $Mcc "$root\data\build_fingerprint.json" }
Gate 'hook-patterns'     { python -I "$root\tools\shared\check_mod_patterns.py" "$root\mcc-ap" $Mcc }
Gate 'hardcoded-offsets' { python -I "$root\tools\shared\check_hardcoded_offsets.py" "$root\mcc-ap" "$root\data\hardcoded_offsets.json" $Mcc }
Gate 'ce-symbols'        { python -I "$root\tools\h1\ce_symbols.py" "$root\mcc-ap\HaloAP_DLL\hooks\kill_hook.cpp" "$Mcc\halo1\halo1.dll" "$root\data\h1\ce_symbols.json" }
Gate 'effect-commands'   { python -I "$root\tools\h1\check_effect_commands.py" "$root\mcc-ap\HaloAP_DLL\hooks\effect_table.h" "$Mcc\halo1\halo1.dll" "$root\data\h1\effect_commands.json" }
Gate 'effect-natives'    { python -I "$root\tools\h1\check_effect_natives.py" "$root\mcc-ap\HaloAP_DLL\hooks\effect_native.cpp" "$Mcc\halo1\halo1.dll" "$root\data\h1\effect_natives.json" }
Gate 'h2-symbols'        { python -I "$root\tools\h2\h2_symbols.py" "$root\mcc-ap\HaloAP_DLL\hooks\h2_observe.cpp" "$Mcc\halo2\halo2.dll" "$root\data\halo2\h2_symbols.json" }
Gate 'h1-catalog'       { python -I "$root\tools\shared\check_catalog.py" "$root\tools\h1" "$root\data\h1\actors.json" "$root\data\h1\kill_catalog.json" }
Gate 'apworld-killdata'  { python -I "$root\tools\h1\gen_apworld_kills.py" "$root\data\h1\kill_catalog.json" "$root\data\h1\kill_basis.json" "$root\mcc-ap\apworld\halo_mcc\data\halo_ce_kill_data.py" --check }
Gate 'kill-basis'        { python -I "$root\tools\h1\kill_basis.py" "$root\data\h1\telemetry" "$root\data\h1\variant_teams.json" "$root\data\h1\kill_basis.json" --check }
Gate 'h2-missions'       { python -I "$root\tools\h2\gen_apworld_missions.py" "$root\data\halo2\missions.json" "$root\mcc-ap\apworld\halo_mcc\data\halo2_location_data.py" --check }
Gate 'h2-skulls'         { python -I "$root\tools\h2\build_skulls.py" "$root\data\halo2\missions.json" "$root\data\halo2\skulls.json" --check }
Gate 'apworld-h2skulls'  { python -I "$root\tools\h2\gen_apworld_skulls.py" "$root\data\halo2\skulls.json" "$root\mcc-ap\apworld\halo_mcc\data\halo2_skull_data.py" --check }
Gate 'launcher-h2skulls' { python -I "$root\tools\h2\gen_launcher_skulls.py" "$root\data\halo2\skulls.json" "$root\mcc-ap\HaloAP_launcher\Data\h2_skull_map.h" --check }
Gate 'launcher-killmap'  { python -I "$root\tools\h1\gen_launcher_kills.py" "$root\data\h1\kill_catalog.json" "$root\data\h1\variants.json" "$root\data\h1\variant_teams.json" "$root\data\h1\kill_basis.json" "$root\mcc-ap\HaloAP_launcher\Data\kill_map.h" --check }
Gate 'launcher-h2map'    { python -I "$root\tools\h2\gen_launcher_missions.py" "$root\data\halo2\missions.json" "$root\mcc-ap\HaloAP_launcher\Data\h2_map.h" --check }
if (Test-Path "$root\dist\HaloAP-release") {
    Gate 'release-package'   { python -I "$root\tools\release_pack.py" check "$root\dist\HaloAP-release" }
} else {
    "SKIP   release-package      dist/HaloAP-release not built (tools/package-release.ps1)"
}
Gate 'mod-build'      { powershell -NoProfile -File "$root\tools\build-mod.ps1" }
Gate 'native-tests'      { powershell -NoProfile -File "$root\tools\build-native-tests.ps1" }
if (Test-Path "$root\.toolchain\ap-run\worlds\halo_mcc") {
    Gate 'apworld-tests' { powershell -NoProfile -File "$root\tools\run-ap-tests.ps1" }
} else {
    "SKIP   apworld-tests        .toolchain/ap-run not set up (docs/TOOLCHAIN.md)"
}
exit $fail
