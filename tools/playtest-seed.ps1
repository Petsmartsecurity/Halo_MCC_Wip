# Generates a local seed from playtest/players/*.yaml (throwaway "Telemetry" slot, all missions unlocked).
# -Effects: uses playtest/players-effects/*.yaml (slot "Effects", effect_items on) and writes playtest/seed-effects instead.
param([switch]$Effects)
$root = Split-Path $PSScriptRoot -Parent
$players = if ($Effects) { 'players-effects' } else { 'players' }
$out = if ($Effects) { 'seed-effects' } else { 'seed' }
Push-Location "$root\.toolchain\ap-run"
try {
    & "$root\.toolchain\ap-venv\Scripts\python.exe" Generate.py --player_files_path "$root\playtest\$players" `
        --outputpath "$root\playtest\$out" 2>&1 | Where-Object { $_ -notmatch 'creating entrance' } | Select-Object -Last 3
} finally { Pop-Location }
