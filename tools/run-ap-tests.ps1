# Runs the fork's apworld tests inside the Archipelago worktree (.toolchain/ap-run, junctioned to mcc-ap/apworld).
$root = Split-Path $PSScriptRoot -Parent
Push-Location "$root\.toolchain\ap-run"
try { & "$root\.toolchain\ap-venv\Scripts\python.exe" -m unittest discover -s worlds/halo_mcc/test -t . 2>&1 | Select-String -Pattern '^(Ran|OK|FAILED|FAIL:|ERROR:)' | ForEach-Object { $_.Line } }
finally { Pop-Location }
exit $LASTEXITCODE
