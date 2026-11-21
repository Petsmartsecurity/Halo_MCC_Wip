# Phase 5.3: launcher milestones + species slice

## Changes
- `tools/h1/gen_launcher_kills.py` (+ `tests/test_gen_launcher_kills.py`): writes `mcc-ap/HaloAP_launcher/Data/kill_map.h` from the non-retired catalog + `variants.json`. Per mission: hostile squads (enc, sq), milestones (threshold -> id), species -> id, variant tag index -> species. Sorted, deterministic, `--check` exits 1 on drift. Gate `launcher-killmap` added after `apworld-killdata`.
- `kill_tracker.h/.cpp`: pure `KillTracker(KillTables)`; `OnMissionLoad(code)`, `OnEvent(AiEvent)` -> newly earned IDs. Rules as specified (kill only; scripted `ekf & 0x20` ignored; hostile catalog squad only; dedupe by actor handle per run; milestone at count >= threshold; species on first counted kill of that variant's species; each ID once per tracker lifetime). Unknown/empty mission tracks nothing. Counts are per run (documented in the header).
- `ap_bridge.*`: tracker always runs (fed on MISSION_LOAD, MISSION_COMPLETE clears it, KILL/ERASE). `killsanity` read from slot data (int, default 0) in OnSlotConnected. IDs are sent via `SendLocation` only when killsanity >= 1; otherwise held in `m_killEarned`, and flushed on slot connect if killsanity >= 1 (so pre-connect kills are not lost). Each earned check is logged to stdout. Telemetry writes unchanged. Guarded by `m_killMutex`.
- vcxproj: added kill_tracker.cpp/.h and Data/kill_map.h.
- Tests: `mcc-ap/tests/test_kill_tracker.cpp` (injected table: thresholds, dedupe, scripted/ERASE/non-hostile ignored, species once, variant low-16 match, mission switch resets count, no repeats; plus real a10 table: IDs 1010019000-04). Added to `tools/build-native-tests.ps1`.

## Decisions
- `SendLocation` verified safe from the pipe thread: it only takes `m_pendingMutex`/`m_checkedMutex` and atomics (MISSION_COMPLETE already does this). It also calls `SendCompletionState` per new ID (a few extra COMPLETED messages to the DLL; harmless).
- Slot-data send happens after pending-file Bind/Reconcile, before `m_slotConnected` is set, so the first flush carries it.
- `m_killsanity` persists across reconnects; slot data re-read on each connect.
- Variants table includes all variants (not filtered to species with locations); lookup misses are harmless.
- ERASE events are fed but ignored (kill only).

## Gates
All PASS (unit-tests, build-fingerprint, hook-patterns, hardcoded-offsets, ce-symbols, h1-catalog, apworld-killdata, launcher-killmap, mod-build, native-tests, apworld-tests).

## Unverified without a live game
- End-to-end send to a real/local AP server (Phase 6.2 replay test).
- Real telemetry: that hostile (enc, sq) pairs and `var & 0xFFFF` indices in live events match the catalog/variants; that actor handles are stable per actor within a run.
- Whether `ekf` 0x20 reliably marks scripted kills in practice (ADR-003 R item).
- No KILLSANITY pipe message to the DLL was added (launcher does the counting, so the DLL does not need it).
