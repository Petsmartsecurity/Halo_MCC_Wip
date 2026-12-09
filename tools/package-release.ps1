# PLAN 6.R: builds the friends' release package into dist/HaloAP-release/ (local only, never published; does not touch
# dist/HaloAP-playtest or the MCC install). Contents: launcher + HaloAP.dll + bink2w64.dll proxy + OpenSSL DLLs,
# halo_mcc.apworld, HaloMCC-template.yaml, FRIENDS-SETUP.md.
# The binaries are built from a COPY of mcc-ap in %TEMP% with neutral paths (mcc-ap/Directory.Build.props:
# /PDBALTPATH:%_PDB%, /d1trimfile), then scanned: the package fails if a user name or user folder is still inside.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$msb = 'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe'
if (-not (Test-Path $msb)) { 'MSBuild not found (see docs/TOOLCHAIN.md)'; exit 1 }
$py = 'python'
$apPython = "$root\.toolchain\ap-venv\Scripts\python.exe"
$apRun = "$root\.toolchain\ap-run"
$out = "$root\dist\HaloAP-release"

# 1. neutral build in a temp copy
$tmp = Join-Path $env:TEMP 'haloap-neutral-build'
if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
New-Item -ItemType Directory -Force "$tmp\mcc-ap" | Out-Null
robocopy "$root\mcc-ap" "$tmp\mcc-ap" /E /XD x64 obj bin apworld tests Docs .git /NFL /NDL /NJH /NJS /NP | Out-Null
Push-Location "$tmp\mcc-ap"
try {
    & $msb 'MCC AP.slnx' /m /t:Rebuild /p:Configuration=Release /p:Platform=x64 /p:PlatformToolset=v143 /p:HaloApNeutral=true /v:minimal /nologo /clp:ErrorsOnly
    if ($LASTEXITCODE -ne 0) { 'neutral build failed'; exit 1 }
} finally { Pop-Location }
$rel = "$tmp\mcc-ap\x64\Release"
foreach ($f in 'HaloAP_launcher.exe', 'HaloAP.dll', 'Bink2w64.dll') {
    if (-not (Test-Path "$rel\$f")) { "build output missing: $f"; exit 1 }
}

# 2. assemble. Only the package's own files are replaced: a player may be using this folder (haloap_config.txt, the
# per-seed haloap_pending_* / haloap_effects_* state and telemetry live next to the launcher), so nothing else is deleted
# (2026-11-28: a full wipe removed a live session's effect cursor). Refuse while a launcher from this folder runs.
$running = Get-Process HaloAP_launcher -ErrorAction SilentlyContinue | Where-Object { $_.Path -and ($_.Path -like "$out\*") }
if ($running) { "the launcher in $out is running (PID $($running.Id -join ', ')): quit MCC and the launcher first"; exit 1 }
$pkgFiles = 'HaloAP_launcher.exe', 'HaloAP.dll', 'bink2w64.dll', 'libssl-3-x64.dll', 'libcrypto-3-x64.dll', 'FRIENDS-SETUP.md',
            'halo_mcc.apworld', 'HaloMCC-template.yaml'
New-Item -ItemType Directory -Force $out | Out-Null
foreach ($f in $pkgFiles) { if (Test-Path "$out\$f") { Remove-Item -Force "$out\$f" } }
Copy-Item "$rel\HaloAP_launcher.exe", "$rel\HaloAP.dll" -Destination $out
Copy-Item "$rel\Bink2w64.dll" -Destination "$out\bink2w64.dll"   # name the launcher looks for
$ssl = 'C:\Program Files\OpenSSL-Win64\bin'
Copy-Item "$ssl\libssl-3-x64.dll", "$ssl\libcrypto-3-x64.dll" -Destination $out
Copy-Item "$root\docs\FRIENDS-SETUP.md" -Destination $out

# 3. apworld (AP's own packaging layout), then the yaml template from AP's generator with Halo 2 hidden (no experimental env)
& $py -I "$root\tools\release_pack.py" apworld "$root\mcc-ap\apworld\halo_mcc" "$out\halo_mcc.apworld"
if ($LASTEXITCODE -ne 0) { 'apworld packaging failed'; exit 1 }
$tpl = Join-Path $env:TEMP 'haloap-template'
if (Test-Path $tpl) { Remove-Item -Recurse -Force $tpl }
New-Item -ItemType Directory -Force $tpl | Out-Null
Remove-Item Env:\HALOAP_EXPERIMENTAL -ErrorAction SilentlyContinue
$env:SKIP_REQUIREMENTS_UPDATE = '1'   # without it ModuleUpdate can stop at an input() prompt and hang forever (2026-12-09, same as run-ap-tests.ps1)
Push-Location $apRun
try {
    '' | & $apPython -W ignore -c "import Options,sys; Options.generate_yaml_templates(sys.argv[1], generate_hidden=False)" $tpl
    if ($LASTEXITCODE -ne 0) { 'template generation failed'; exit 1 }
} finally { Pop-Location }
Copy-Item "$tpl\Halo The Master Chief Collection.yaml" "$out\HaloMCC-template.yaml"

# 4. gate: neutral binaries, valid apworld, template + docs present
& $py -I "$root\tools\release_pack.py" check $out
if ($LASTEXITCODE -ne 0) { exit 1 }
Get-ChildItem $out | Select-Object Name, Length | Format-Table -AutoSize | Out-String
"packaged: $out"
