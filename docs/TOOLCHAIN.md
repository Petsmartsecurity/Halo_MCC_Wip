# Toolchain (installed 2026-11-21, user-approved)

| Tool | Where | Notes |
|---|---|---|
| VS 2022 Build Tools 17.14 (MSVC v143, Win SDK 22621) | system install via winget | builds `mcc-ap/MCC AP.slnx` |
| Ghidra 12.2 | `.toolchain/ghidra_12.2_PUBLIC` (sha256 2c2cd776…be67, matches release notes) | headless: `support/analyzeHeadless.bat` |
| Temurin JDK 25.0.5.1 | `.toolchain/jdk-25.0.5.1+2` (sha256 849d380a…eb5b, matches Adoptium) | used only by Ghidra; system Java 17 is untouched |
| Python 3.14 | system | project tools/tests (stdlib only) |

## Ghidra gotchas (both are fixed in `support/launch.properties`)
1. Ghidra 12.x needs **JDK 25** (`Ghidra/application.properties: application.java.min=25`); JDK 21 is rejected.
2. This app sandboxes `%APPDATA%`, redirecting it into the Claude package cache. Felix (OSGi) then fails with
   "The data file must be inside the data dir". Fix: `VMARGS=-Dapplication.settingsdir=<8.3 short path of
   .toolchain/ghidra-settings>`. Use the short path because launch.properties splits VMARGS on spaces
   ("Claude Root").
