# Runs the fork's apworld tests inside the Archipelago worktree (.toolchain/ap-run, junctioned to mcc-ap/apworld).
# SKIP_REQUIREMENTS_UPDATE: ap-run is pinned to 0.6.8; without it ModuleUpdate may stop at an input() prompt to pip-install, which hangs
# forever in a non-interactive shell (2026-12-09: three gate runs hung for hours at ~0 CPU). stdin comes from an empty pipe so any other
# prompt gets EOF at once instead of waiting.
$env:SKIP_REQUIREMENTS_UPDATE = '1'
$root = Split-Path $PSScriptRoot -Parent
Push-Location "$root\.toolchain\ap-run"
try { '' | & "$root\.toolchain\ap-venv\Scripts\python.exe" -m unittest discover -s worlds/halo_mcc/test -t . 2>&1 | Select-String -Pattern '^(Ran|OK|FAILED|FAIL:|ERROR:)' | ForEach-Object { $_.Line } }
finally { Pop-Location }
exit $LASTEXITCODE
