# Run a ghidra/ script against an already-analyzed project (see ghidra_analyze.ps1). Read-only, no re-analysis.
# Usage: tools/shared/ghidra_query.ps1 -Name halo1 -Program halo1.dll -Script Decompile.java -ScriptArgs 0xb1cfc0,0xb1a828
param([Parameter(Mandatory)][string]$Name, [Parameter(Mandatory)][string]$Program,
      [string]$Script = 'Decompile.java', [string]$ScriptArgs = '', [string]$MaxMem = '8G')
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$g = "$root\.toolchain\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat"
$env:GHIDRA_HEADLESS_MAXMEM = $MaxMem
$tag = [IO.Path]::GetFileNameWithoutExtension($Script)
$out = & $g "$root\re-projects" $Name -process $Program -noanalysis -readOnly `
    -scriptPath "$PSScriptRoot\ghidra" -postScript $Script ($ScriptArgs -replace ',', ':') 2>&1 | Out-String
$lines = $out -split "`n" | Where-Object { $_ -match "$tag\.java> " } | ForEach-Object { (($_ -split "$tag\.java> ", 2)[1] -replace ' \(GhidraScript\)\s*$', '') }
if (-not $lines) { $out -split "`n" | Where-Object { $_ -match 'ERROR|Exception' } | Select-Object -First 10; exit 1 }
$lines
