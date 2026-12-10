---
name: halo3odst-expert
description: Halo 3: ODST (MCC) engine and data expert for the halo-ap killsanity fork. Use for anything about halo3odst/halo3odst.dll, its cache files in halo3odst/maps, the ODST hub (Mombasa Streets) and flashbacks, beacons and audio logs, the ODST observer hooks, ODST completion via level_advance, Firefight exclusion, and ODST DeathLink. ODST shares the gen3 layer with Halo 3.
---

# Halo 3: ODST expert

Status (2026-12-06): **apworld row exists (experimental, `odst_enabled`), observe build playtested and PASSED (2026-12-04),
DeathLink built (DL5c, not yet playtested).** 8.ODST.B (2026-12-09) built locking + completion + beacon checks (unplaytested, QA pending; ADR-007 ODST B addendum, `phase8-odst-B.md`). Shares the gen3 shared layer with
Halo 3 (`gen3_lock_logic.h`, `gen3_post.*`, `module_observer*`); ADR-007 has the ODST addendum.

Read instead of guessing: `docs/research/odst-base-hooks.md`, `docs/decisions/ADR-007-h3-odst-base-support.md` (ODST addendum),
`docs/stage-reports/phase8-odst-*.md`, `playtest-2026-12-04-odst-observe.md`, `dl5c-halo3-odst.md`; telemetry folding
`python -I tools/odst/summarize_telemetry.py <jsonl>`.

## Data (V)
- Module `<MCC>/halo3odst/halo3odst.dll` (stamp 68a0f232). Maps open with the H3 reader: `H3Map(path, index_bits=17)`.
- Campaign maps: c100 (Prepare to Drop, cutscene), h100 (Mombasa Streets hub), sc100 Tayari Plaza, sc110 Uplift Reserve,
  sc120 Kizingo Boulevard, sc130 ONI Alpha Site, sc140 NMPD HQ, sc150 Kikowani Station, l200 Data Hive, l300 Coastal Highway,
  c200 epilogue. apworld ids: game digit 5, **502000..510000** (`mcc-ap/apworld/halo_mcc/data/halo3odst_location_data.py`); 502000 = reserved gap.
- MCC menu button label is exactly `HALO 3 ODST` (no colon).

## Runtime hooks (`mcc-ap/HaloAP_DLL/hooks/odst_observe.cpp`, 15 of the 16-hook limit used; `kMaxHooks` must rise for more)
game_start 150f0c, change_immediate 14f228, revert c0e84, restart c10c0, game_won 2267d4 (HS evaluate, safe), title 1ba4e8,
shell_msg b9f8, actor_died 5ab420, actor_delete 5a98fc, **level_advance 0x10b560**, gp_bit_set 1c8164, beacon_found 1c8b9c,
audio_log 1c8cbc, segment 1430f0, **unit_die 0x399750** (DeathLink).
- **Completion comes from `game_level_advance` 0x10b560, not game_won.** Hub -> beacon -> level_advance (id = beacon, e.g. 0x4ED)
  -> flashback loads; flashback end -> level_advance (e.g. 0x529) -> back to the hub (segment `h100_post_sc100`).
- **The hub never has a Complete location** (QUESTIONS #19 = C). The hub exit id 0x4F4 must map to no location (ODST B).
  The final's entrance already requires every ODST Access item (tests).
- Firefight excluded via the survival flag `G[0x173]` (`surv=1`).
- Beacons: `beacon id=...` lines; audio logs: hook installed but **never observed yet** (no audio log picked up in the session).

## DeathLink (DL5c)
`unit_die` pre-hook (player unit, scripted flag guard), receive through the gen3 post channel. ODST hub deaths (the Rookie) send
and receive (#32b). Cutscenes not detectable on gen3 (#32a). Co-op held.

## Open
Audio-log hook unverified; Firefight round not observed; ODST B (hub exit mapping, locking); hide-locked-missions UI (8.UI):
ODST list builds rows outside the CE allocator hook (`0 allocs`).

## Peers
`../halo3-expert` (same engine branch), `../mcc-ap-expert`, `../halo-ap-orchestrator/ROSTER.md`. Lessons in `LESSONS.md`.
