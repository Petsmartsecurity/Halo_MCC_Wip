# Stage report 8.ODST.0 - Halo 3: ODST scoping and data pass

Tier T1 (gates + diff read). Date 2026-11-24. Read-only on the MCC install; no downloads; nothing edited under mcc-ap/, docs/PLAN.md, QUESTIONS.md or other agents' files.

## Delivered
- `docs/research/odst-ap-design.md`: install facts, hub-and-spoke mission model, AP design (pool, locks, completion, locations, IDs, kill block game=5), hook strategy, DLL scoping, step table 8.ODST.0-11, proposed questions D1-D5, risks.
- `tools/odst/build_missions.py` -> `data/odst/missions.json` (11 missions, MCC order, scenario facts, titles, beacons, audio-log scripts, 72 segments); `tests/test_odst_missions.py` (frozen order, hub facts, byte-identical regeneration, skips without MCC). Passes.
- `tools/odst/enum_actors.py` -> `data/odst/actors.json` (squads, groups, characters, team resolution, per-difficulty counts); regenerates deterministically (`--check`).
- `tools/odst/dll_scope.py` (PE/export/script-table scan). `re-projects/odst` Ghidra project built (4 min).
- Reuses `tools/h3/maplib.py` unchanged (imported by path); ODST needs index_bits=17 only.

## Key findings
- ODST maps open with the H3 reader (11/11). `campaign.map`/`shared.map` do not (section table) - note for the H3 owner.
- Hub-and-spoke: 6 beacons in h100, flashbacks end via `game_won`, hub exits via `game_level_advance "l200"`. Engine keeps `gp_*` progress store incl. 30 audio-log flags.
- Script table and evaluate stubs match halo3.dll in shape; ODST adds game_level_advance/prepare, gp_notify_beacon_found/audio_log_accessed, pda_activate_beacon. `game_won` differs (ODST-only handler). 14/14 H2 signatures miss in both DLLs; no H3 signature doc existed to replay.
- No squad is "initially placed"; enemy units are team `prophet`, Engineers `covenant`.

## Not done / unverified
- Gates (`tools/run-gates.ps1`) not run; new gate for `odst-missions` not registered (REGISTRY.md and run-gates.ps1 not mine to edit).
- Progress-store storage, flashback return path, beacon veto, hub respawns: static/hypothesis only (R).
- Clean-slate: no git commit made.
