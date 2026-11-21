# Phase 1 report (2026-11-21)

## Done
- Release Alpha-1.2.3 assets in `upstream/release/` (apworld sha256 7d28a4da…fc43). Apworld source committed
  unmodified to the fork (`mcc-ap` commit d21e223).
- VS 2022 Build Tools 17.14 (MSVC 14.44, SDK 10.0.22621). Ghidra 12.2 + JDK 25 in `.toolchain/`, headless
  import smoke-tested. See `docs/TOOLCHAIN.md`.
- **HaloAP.dll and the Bink2w64.dll proxy build** from the untouched fork:
  `MSBuild "MCC AP.slnx" /p:Configuration=Release /p:Platform=x64 /p:PlatformToolset=v143`.
  Every pipe-protocol string and every `[hook]` log line in our DLL matches the released HaloAP.dll exactly.

## Not done / blocked
- **Launcher does not build**: it expects the OpenSSL 3 dev kit at `C:\Program Files\OpenSSL-Win64`. That's a
  new system install, so it needs the user's OK. Until then we can use the released launcher binary.
- Projects target toolset v145 (VS 2026); we override to v143 on the command line. The vcxproj files are
  untouched. Building with v145 needs the VC workload added to the existing VS 2026 Build Tools.
- Archipelago's tests need Python 3.12.10–3.13 (installed: 3.11, 3.14). Pending the user's OK for a portable 3.13.

## Phase 0 QA follow-up (docs/stage-reports/phase0-qa.md): all 6 major + 14 minor addressed
M1 effective actor sets (catalog now 388 enc / 1,591 squads / 45 ms / 52 species) · M2 module-scoped pattern
gate · M3 byte-array sigs + hard-coded offset manifest gate · M4 append-only gate vs git HEAD (+3 tests) ·
M5 sequential encounter IDs · M6 golden test over all 10 missions · minors 1–14 (gate exit codes, true match
counts, fingerprint removals, normal_zero flag, raw strings, stronger tests, old-ID validation, header scan,
utf-8, doc totals).
Gates: 5/5 PASS.

## Update (same day, after the user approved OpenSSL + Python 3.13)
- OpenSSL 3.5.9 dev kit installed. The launcher now gets past OpenSSL but fails on `zlib.h`: upstream's project
  compiles `thirdparty/zlib/*.c`, but that folder was never committed. Needs zlib 1.3.2 sources (user OK pending).
- Portable Python 3.13 + Archipelago venv + worktree are up. Running the apworld confirmed all three upstream bugs.
  Fixed in fork commit 75f84c5 with tests: 19 tests across 4 option combos, all passing. New gate `apworld-tests`;
  a deliberately failing probe test proved the gate turns red.

## Update 2 — Phase 1 complete
- zlib 1.3.2 vendored (GitHub asset byte-identical to zlib.net fossils; GPG import blocked by the sandbox, so the
  signature's key ID matched Mark Adler's but wasn't cryptographically checked). All three binaries build.
- Launcher: all 70 app-level strings identical to release; only the PDB path differs (privacy item for Phase 7).
- AP generic suite (385 tests, all worlds): 1 failure, ours, caused by my import (packager fields). Fixed and
  re-run: OK. Gates now 7/7 PASS (`mod-build` added).
