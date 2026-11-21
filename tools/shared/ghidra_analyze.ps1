# Full Ghidra auto-analysis of a game binary into a persistent project (re-projects/<Name>, gitignored), so later
# queries (ghidra_query.ps1) run in seconds with -noanalysis. Read-only on the binary itself.
# Usage: tools/shared/ghidra_analyze.ps1 -Binary <path> -Name halo1     Log: .toolchain/logs/ghidra-<Name>.log
param([Parameter(Mandatory)][string]$Binary, [Parameter(Mandatory)][string]$Name, [string]$MaxMem = '12G')
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$g = "$root\.toolchain\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat"
$projDir = "$root\re-projects"   # Ghidra refuses project paths with a '.'-prefixed folder (so not .toolchain)
$log = "$root\.toolchain\logs\ghidra-$Name.log"
New-Item -ItemType Directory -Force $projDir, (Split-Path $log) | Out-Null
$env:GHIDRA_HEADLESS_MAXMEM = $MaxMem
$start = Get-Date
"[$start] analyzing $Binary into $projDir\$Name (heap $MaxMem)" | Tee-Object -FilePath $log
& $g $projDir $Name -import $Binary -overwrite -analysisTimeoutPerFile 14400 2>&1 |
    ForEach-Object { $_ | Out-File -FilePath $log -Append -Encoding utf8; if ($_ -match 'ERROR|REPORT|Analysis|complete|succeeded') { $_ } }
$code = $LASTEXITCODE
"[$(Get-Date)] done in $([int]((Get-Date) - $start).TotalMinutes) min, exit $code" | Tee-Object -FilePath $log -Append
exit $code
