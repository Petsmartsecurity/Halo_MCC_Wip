# One-click playtest start (no Claude needed): starts the local AP server in its own window if nothing is listening
# on localhost:38281 yet, waits for it, then starts the playtest launcher. The server resumes the seed's .apsave, so
# progress carries over between sessions. Double-click Start-Playtest.cmd in the project root to run this.
$root = Split-Path $PSScriptRoot -Parent
$launcher = "$root\dist\HaloAP-playtest\HaloAP_launcher.exe"
function Test-Port { [bool](Get-NetTCPConnection -State Listen -LocalPort 38281 -ErrorAction SilentlyContinue) }

if (-not (Test-Path $launcher)) { "Launcher not found: $launcher (rebuild with tools\package-playtest.ps1)"; Read-Host 'Press Enter'; exit 1 }
if (Test-Port) {
    'AP server already running on localhost:38281.'
} else {
    'Starting the local AP server in a new window (leave it open while you play)...'
    Start-Process powershell -ArgumentList '-NoProfile', '-NoExit', '-File', "`"$root\tools\playtest-server.ps1`"" -WindowStyle Normal
    $deadline = (Get-Date).AddSeconds(90)
    while (-not (Test-Port) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 2 }
    if (-not (Test-Port)) { 'The server did not start within 90 s. Check its window for errors.'; Read-Host 'Press Enter'; exit 1 }
    'Server is up.'
}
''
'Starting the launcher. When asked: server  localhost:38281   slot  Telemetry   password  (none)'
'Quit MCC from the game menu before closing the launcher.'
Start-Process -FilePath $launcher -WorkingDirectory (Split-Path $launcher)
Start-Sleep -Seconds 5
