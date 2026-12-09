# Collects one playtest's logs into a single zip on the Desktop, ready to send back.
# Usage (right-click > Run with PowerShell, or from a PowerShell window):
#   powershell -ExecutionPolicy Bypass -File collect-playtest-logs.ps1 -Tester Alex
# Options: -Hours 12 (how far back to look, default 12), -LauncherDir <folder with HaloAP_launcher.exe>,
#          -ServerLogDir <Archipelago logs folder>. Without them it looks in the usual places (listed in the summary).
# Reads only; copies files into a temp folder, zips it, deletes the temp folder. Never touches the MCC install.
param(
    [string]$Tester = $env:USERNAME,
    [int]$Hours = 12,
    [string]$LauncherDir = '',
    [string]$ServerLogDir = ''
)
$ErrorActionPreference = 'Stop'
$since = (Get-Date).AddHours(-$Hours)
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$safeTester = ($Tester -replace '[^A-Za-z0-9_-]', '_')
$work = Join-Path $env:TEMP "haloap-logs-$stamp"
New-Item -ItemType Directory -Force $work | Out-Null
$summary = @("HaloAP playtest logs - tester '$Tester' - collected $(Get-Date -Format 'yyyy-MM-dd HH:mm') - files newer than $since", '')

function Copy-Newer([string]$label, [string]$dir, [string[]]$patterns, [string]$sub) {
    if (-not $dir -or -not (Test-Path $dir)) { $script:summary += "${label}: folder not found ($dir)"; return }
    $dest = Join-Path $work $sub
    New-Item -ItemType Directory -Force $dest | Out-Null
    $n = 0
    foreach ($p in $patterns) {
        Get-ChildItem -Path $dir -Filter $p -File -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -ge $since } | ForEach-Object {
            Copy-Item $_.FullName $dest; $n++
        }
    }
    $script:summary += "${label}: $n file(s) from $dir"
}

# 1. DLL console logs (one per MCC start)
Copy-Newer 'DLL logs' (Join-Path $env:LOCALAPPDATA 'HaloAP') @('haloap_dll_*.log') 'dll'

# 2. Launcher telemetry + config (next to HaloAP_launcher.exe)
if (-not $LauncherDir) {
    foreach ($c in @($PSScriptRoot, (Join-Path $PSScriptRoot '..\dist\HaloAP-release'), (Join-Path $PSScriptRoot 'HaloAP-release'))) {
        if ($c -and (Test-Path (Join-Path $c 'HaloAP_launcher.exe'))) { $LauncherDir = (Resolve-Path $c).Path; break }
    }
}
Copy-Newer 'Launcher telemetry' $LauncherDir @('haloap_telemetry_*.jsonl') 'launcher'
if ($LauncherDir -and (Test-Path (Join-Path $LauncherDir 'haloap_config.txt'))) {
    Copy-Item (Join-Path $LauncherDir 'haloap_config.txt') (Join-Path $work 'launcher')
    $summary += 'Launcher config: haloap_config.txt copied'
}

# 3. Archipelago server logs (an installed Archipelago, or the repo's .toolchain)
$serverDirs = if ($ServerLogDir) { @($ServerLogDir) } else {
    @('C:\ProgramData\Archipelago\logs', (Join-Path $PSScriptRoot '..\.toolchain\ap-run\logs'), (Join-Path $env:LOCALAPPDATA 'Archipelago\logs')) |
        Where-Object { Test-Path $_ } | ForEach-Object { (Resolve-Path $_).Path }
}
if (-not $serverDirs) { $summary += 'Server logs: no Archipelago logs folder found (add -ServerLogDir)' }
$i = 0
foreach ($d in $serverDirs) { $i++; Copy-Newer 'Server logs' $d @('Server_*.txt', 'Generate_*.txt') "server$i" }

$summary += '', 'If a count is 0 or a folder was not found, add -LauncherDir / -ServerLogDir, or -Hours 24.'
$summary | Set-Content -Encoding utf8 (Join-Path $work 'SUMMARY.txt')

$desktop = [Environment]::GetFolderPath('Desktop')
$zip = Join-Path $desktop "HaloAP-playtest-logs-$safeTester-$stamp.zip"
Compress-Archive -Path (Join-Path $work '*') -DestinationPath $zip -Force
Remove-Item -Recurse -Force $work
$summary | ForEach-Object { $_ }
"`nZip: $zip  (send this file back)"
