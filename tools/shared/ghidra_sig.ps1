# Disassemble <Count> instructions at each RVA of a binary with headless Ghidra (no analysis, read-only) and print
# stable signatures. Usage: tools/shared/ghidra_sig.ps1 -Binary <path> -Rvas 0xac3854,0x1234 [-Count 24]
param([Parameter(Mandatory)][string]$Binary, [Parameter(Mandatory)][string]$Rvas, [int]$Count = 24)
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$g = "$root\.toolchain\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat"
$proj = Join-Path $env:TEMP "halo-ap-ghidra-$PID"
New-Item -ItemType Directory -Force $proj | Out-Null
try {
    $out = & $g $proj sig -import $Binary -noanalysis -readOnly -deleteProject `
        -scriptPath "$PSScriptRoot\ghidra" -postScript DumpSig.java $Count ($Rvas -replace ',', ':') 2>&1 | Out-String
    $out -split "`n" | Where-Object { $_ -match 'DumpSig.java> (RVA|INS) ' } | ForEach-Object { ($_ -split 'DumpSig.java> ', 2)[1].Trim() }
} finally {
    Remove-Item -Recurse -Force $proj -ErrorAction SilentlyContinue
}
