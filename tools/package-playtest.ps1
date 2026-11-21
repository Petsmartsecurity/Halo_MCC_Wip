# Builds the fork and assembles a runnable playtest folder: dist/HaloAP-playtest/
# (launcher, HaloAP.dll, bink2w64.dll proxy, OpenSSL runtime DLLs). Does not touch the MCC install.
$root = Split-Path $PSScriptRoot -Parent
& powershell -NoProfile -File "$PSScriptRoot\build-mod.ps1"
if ($LASTEXITCODE -ne 0) { 'build failed'; exit 1 }
$out = "$root\dist\HaloAP-playtest"
New-Item -ItemType Directory -Force $out | Out-Null
$rel = "$root\mcc-ap\x64\Release"
Copy-Item "$rel\HaloAP_launcher.exe", "$rel\HaloAP.dll" -Destination $out -Force
Copy-Item "$rel\Bink2w64.dll" -Destination "$out\bink2w64.dll" -Force   # name the launcher looks for
$ssl = 'C:\Program Files\OpenSSL-Win64\bin'
Copy-Item "$ssl\libssl-3-x64.dll", "$ssl\libcrypto-3-x64.dll" -Destination $out -Force
Get-ChildItem $out | Select-Object Name, Length | Format-Table -AutoSize | Out-String
"packaged: $out"
