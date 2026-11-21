# Generates a local seed from playtest/players/*.yaml (throwaway "Telemetry" slot, all missions unlocked).
$root = Split-Path $PSScriptRoot -Parent
Push-Location "$root\.toolchain\ap-run"
try {
    & "$root\.toolchain\ap-venv\Scripts\python.exe" Generate.py --player_files_path "$root\playtest\players" `
        --outputpath "$root\playtest\seed" 2>&1 | Where-Object { $_ -notmatch 'creating entrance' } | Select-Object -Last 3
} finally { Pop-Location }
