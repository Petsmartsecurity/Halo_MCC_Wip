# Generates a local seed from playtest/players/*.yaml (throwaway "Telemetry" slot, all missions unlocked).
# -Effects: uses playtest/players-effects/*.yaml (slot "Effects", effect_items on) and writes playtest/seed-effects instead.
param([switch]$Effects, [string]$PlayersDir = '', [string]$OutDir = '')   # -PlayersDir / -OutDir: folder names under playtest\ (e.g. players-odst-2026-12-10 / seed-odst-2026-12-10)
$env:SKIP_REQUIREMENTS_UPDATE = '1'  # ap-run is pinned to 0.6.8; newer installed packages are fine, never prompt to pip-install
$root = Split-Path $PSScriptRoot -Parent
$players = if ($Effects) { 'players-effects' } else { 'players' }
$out = if ($Effects) { 'seed-effects' } else { 'seed' }
if ($PlayersDir) { $players = $PlayersDir }
if ($OutDir) { $out = $OutDir }
Push-Location "$root\.toolchain\ap-run"
try {
    '' | & "$root\.toolchain\ap-venv\Scripts\python.exe" Generate.py --player_files_path "$root\playtest\$players" `
        --outputpath "$root\playtest\$out" 2>&1 | Where-Object { $_ -notmatch 'creating entrance' } | Select-Object -Last 3
} finally { Pop-Location }
