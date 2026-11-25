# Phase 5.5: campaign difficulty in telemetry (QUESTIONS #6)

## What changed
- **DLL** (`mcc-ap/HaloAP_DLL/hooks/mission_load.cpp`): the CE `MISSION_LOAD` pipe message now ends with ` diff=<n>` (-1 =
  unreadable). The difficulty is read read-only (`__try`, never writes) from the game globals block, after the original
  `BeginMissionLoad` returns (the message used to be sent before it; nothing else depended on the order).
- **Shared** (`mcc-ap/HaloAP_Shared/shared/difficulty.h`): offset, `DifficultyName`, `DifficultyJson`, `ParseDiffToken`.
- **Launcher**: `TelemetryLog::MissionLoad(mission, difficulty)` writes `"difficulty":"easy|normal|heroic|legendary"` (the raw
  number for other values, no field when unreadable). `ap_bridge.cpp` parses ` diff=` from the message; an old DLL or a
  missing field changes nothing. Halo 2 `h2` lines that carry ` diff=<n>` get the same field (`TelemetryLog::H2`).
- **Tools**: `tools/h1/difficulty.py` (group name per run; no field = `normal`). `kill_basis.py`: `basis`/`swarm_basis`
  are the Normal group (committed output byte-identical), other difficulties go to `by_difficulty`, runs that logged a
  difficulty carry it. `reachability.py`: folds one difficulty (`--difficulty`, default normal); committed
  `reachability.json` byte-identical.
- **Docs**: `telemetry-format.md`, `PLAYTEST.md`, `FRIENDS-SETUP.md` (friends need not say which difficulty), PLAN 5.5 ticked.
- **Tests**: native (`test_pipe_protocol.cpp`: parse, names, telemetry lines incl. H2 and unknown/unreadable values),
  Python (`tests/test_difficulty.py`).

## Where the value lives
- `DAT_182d91330` (RVA 0x2d91330) is the game globals pointer (allocated 0x1f10 bytes by 0xaae97c, 180 reader functions,
  written once). Difficulty = `*(int16*)(*DAT_182d91330 + 0x158)`: **V** (`encounter_place` 0xbe0d54 switches on it,
  `movzx ecx, word [rax+0x158]` at 0xbe0e70: 0/1 normal count, 2 average, 3 insane count).
- Signature (unique in halo1.dll, RVA 0xbe0e65, checked by `hook-patterns` gate):
  `48 8B 05 ? ? ? ? 41 0F B7 F9 0F B7 88 58 01 00 00 66 85 C9 78 ? B8 01 00 00 00 66 3B C8 7E`.
  The RIP-relative operand gives the global; it must lie inside the module image or difficulty is simply not logged.

## Confidence
- V: the field, its offset, the 0/1 | 2 | 3 grouping, signature uniqueness.
- H: names 0 easy, 1 normal, 2 heroic, 3 legendary (the engine only proves the grouping; the standard order is assumed).
- R: (1) a first Heroic and a first Legendary log must show `heroic` / `legendary`; (2) timing: that the globals already hold
  the NEW load's difficulty when `BeginMissionLoad` returns (esp. the first load after changing difficulty in the menu);
  if a log shows the previous mission's value, read it later (first KILL) instead.
