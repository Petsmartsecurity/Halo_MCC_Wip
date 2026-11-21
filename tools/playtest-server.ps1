# Starts a LOCAL Archipelago server (ws://localhost:38281) for the newest seed in playtest/seed/.
# Generate a seed first: tools/playtest-seed.ps1. Stop the server with Ctrl+C.
$root = Split-Path $PSScriptRoot -Parent
$seed = Get-ChildItem "$root\playtest\seed\AP_*.zip" | Sort-Object LastWriteTime | Select-Object -Last 1
if (-not $seed) { 'no seed in playtest/seed (run tools/playtest-seed.ps1)'; exit 1 }
Push-Location "$root\.toolchain\ap-run"
try { & "$root\.toolchain\ap-venv\Scripts\python.exe" MultiServer.py $seed.FullName --host localhost --port 38281 }
finally { Pop-Location }
