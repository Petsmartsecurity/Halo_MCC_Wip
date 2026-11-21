# Toolchain (installed 2026-11-21, user-approved)

| Tool | Where | Notes |
|---|---|---|
| VS 2022 Build Tools 17.14 (MSVC v143, Win SDK 22621) | system install via winget | builds `mcc-ap/MCC AP.slnx` |
| Ghidra 12.2 | `.toolchain/ghidra_12.2_PUBLIC` (sha256 2c2cd776…be67, matches release notes) | headless: `support/analyzeHeadless.bat` |
| Temurin JDK 25.0.5.1 | `.toolchain/jdk-25.0.5.1+2` (sha256 849d380a…eb5b, matches Adoptium) | used only by Ghidra; system Java 17 is untouched |
| Python 3.14 | system | project tools/tests (stdlib only) |
| Python 3.13.17 (portable, PSF NuGet package, SHA512 matched nuget.org) | `.toolchain/python313` | Archipelago needs 3.12.10 to <3.14 |
| Archipelago venv | `.toolchain/ap-venv` | `pip install -r requirements.txt` + `ModuleUpdate.py --yes` |
| Archipelago run tree | `.toolchain/ap-run` (git worktree of upstream/Archipelago) | `worlds/halo_mcc` is a junction to `mcc-ap/apworld/halo_mcc` |
| OpenSSL 3.5.9 LTS dev kit (Shining Light, sha256 matched their published list) | `C:/Program Files/OpenSSL-Win64` | path hard-coded in HaloAP_launcher.vcxproj. winget's 3.6.2 manifest 404s, so it was installed from the vendor's current list |

## Ghidra gotchas (both are fixed in `support/launch.properties`)
1. Ghidra 12.x needs **JDK 25** (`Ghidra/application.properties: application.java.min=25`); JDK 21 is rejected.
2. This app sandboxes `%APPDATA%`, redirecting it into the Claude package cache. Felix (OSGi) then fails with
   "The data file must be inside the data dir". Fix: `VMARGS=-Dapplication.settingsdir=<8.3 short path of
   .toolchain/ghidra-settings>`. Use the short path because launch.properties splits VMARGS on spaces
   ("Claude Root").

## Build
`MSBuild "MCC AP.slnx" /m /p:Configuration=Release /p:Platform=x64 /p:PlatformToolset=v143`. Missing: zlib sources in
`HaloAP_launcher/thirdparty/zlib` (never committed upstream; the release launcher embeds version 1.3.2).
