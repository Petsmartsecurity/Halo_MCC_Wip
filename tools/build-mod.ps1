# Builds the fork (Release x64). Toolset override: projects ask for v145 (VS 2026); we have v143 (docs/TOOLCHAIN.md).
param([string]$Config = 'Release')
$root = Split-Path $PSScriptRoot -Parent
$msb = 'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe'
if (-not (Test-Path $msb)) { 'MSBuild not found (see docs/TOOLCHAIN.md)'; exit 1 }
Push-Location "$root\mcc-ap"
try {
    $out = & $msb 'MCC AP.slnx' /m /p:Configuration=$Config /p:Platform=x64 /p:PlatformToolset=v143 /v:minimal /nologo /clp:ErrorsOnly 2>&1
    $code = $LASTEXITCODE
    $out | Select-Object -Last 10
    $missing = @('HaloAP.dll', 'HaloAP_launcher.exe', 'Bink2w64.dll') | Where-Object { -not (Test-Path "x64\$Config\$_") }
    if ($code -eq 0 -and -not $missing) { "built: HaloAP.dll, HaloAP_launcher.exe, Bink2w64.dll" } else { "build failed (exit $code) missing: $missing"; $code = 1 }
} finally { Pop-Location }
exit $code
