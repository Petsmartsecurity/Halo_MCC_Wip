# Starts a LOCAL Archipelago server (ws://localhost:38281) for the newest seed in playtest/seed/.
# Generate a seed first: tools/playtest-seed.ps1. Stop the server with Ctrl+C.
# -Effects: serves the newest seed in playtest/seed-effects/ (tools/playtest-seed.ps1 -Effects).
param([switch]$Effects)
$env:SKIP_REQUIREMENTS_UPDATE = '1'  # ap-run is pinned to 0.6.8; newer installed packages are fine, never prompt to pip-install
$root = Split-Path $PSScriptRoot -Parent
$dir = if ($Effects) { 'seed-effects' } else { 'seed' }
$seed = Get-ChildItem "$root\playtest\$dir\AP_*.zip" | Sort-Object LastWriteTime | Select-Object -Last 1
if (-not $seed) { "no seed in playtest/$dir (run tools/playtest-seed.ps1)"; exit 1 }
Push-Location "$root\.toolchain\ap-run"
try { & "$root\.toolchain\ap-venv\Scripts\python.exe" MultiServer.py $seed.FullName --host localhost --port 38281 }
finally { Pop-Location }
