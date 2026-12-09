---
name: haloreach-expert
description: Halo: Reach (MCC) engine and data expert for the halo-ap killsanity fork. Use for anything about haloreach/haloreach.dll, its cache files in haloreach/maps, Reach AI placement data, the Reach observer hooks (load, chapters, win script, deaths), Reach DeathLink, Reach skulls (no pickups), and the Reach crash history. Reach is observe-only in the mod today (no apworld row yet).
---

# Halo: Reach expert

Effects (2026-12-09): **8.REACH.FX built** (gate `reach-effect-commands`, Tier A HaloScript cells + six timed skulls through the gen3 post channel, `docs/stage-reports/phase8-reach-FX.md`; not run in a game, the post channel's first caller).
Status (2026-12-08): **8.REACH.B built (locking D5/D7/D9 at change_immediate, completion from the game_won evaluate, chapters via `REACH_CHAPTER:<sid>` keyed (map, string id value), goal counts the Reach final; launcher 1.2.15; experimental, NOT playtested, needs Opus QA).** Observe build PASSED 12-06; DeathLink built (DL5d, not playtested); apworld row 8.REACH.A done. Reach is selectable only with HALOAP_EXPERIMENTAL=1. Order of work: A (apworld row) -> B (locking + checks, ADR-007
Reach addendum first) -> K (kills) -> FX (effects) -> SK (skulls; user wants skulls in the FIRST Reach release, QUESTIONS #23).

Detail lives in docs, read these instead of guessing:
`docs/research/reach-scoping.md`, `reach-base-hooks.md` (hook table, RVAs, runtime items), `reach-skulls.md`;
`docs/stage-reports/phase8-reach-*.md`; crash story `docs/stage-reports/playtest-2026-12-05-reach-nightfall-crash.md`,
`reach-crash-audit.md`, `fix-reach-won-hook.md` (+ `-qa.md`); DeathLink `dl5d-reach.md`, `dl5-qa.md`, `dl5-qa-fixes.md`.

## Install / data (V)
- Module `<MCC>/haloreach/haloreach.dll` (stamp 68a0efe1, build 2025.08.16.178512.1-Release, baseline `data/build_fingerprint.json`).
- Maps `<MCC>/haloreach/maps`: campaign m05, m10, m20, m30, m35, m45, m50, m52, m60, m70, m70_a, m70_bonus; ff*/cex_*/20_.. = MP/Firefight.
- Reader `tools/reach/maplib.py` `ReachMap` over `tools/shared/gen3_maplib.py`: **header 0xA000, pointer magic +0x50000000**.
  Script walk / locale: `tools/shared/scnr_script_walk.py`. Data in `data/reach/` (actors, missions, base hooks, symbols).
- Hostility rule: `null_cov_*` characters count as Covenant; a squad is hostile if ANY of its characters is hostile.
- Kill scan basis = designer count; crew-less vehicles excluded (QUESTIONS #27).
- MCC menu: game button label is exactly `HALO: REACH`; the Reach mission list shows **12 rows** (user, 2026-12-06).

## Runtime hooks (observer `mcc-ap/HaloAP_DLL/hooks/reach_observe.cpp`, all byte-pattern based, all pass hook-callers)
game_start a411c, change_immediate a2e80, revert 16658, restart 35464, **game_won = HS script evaluate 0x1b0810** (NOT the impl),
title (chapter HS evaluate) 1b45b4, shell_msg f1bc, actor_died 6aa488, actor_delete 6a8828, segment (data_mine_set_mission_segment)
db578, **unit_die 0x489aac** (DeathLink send, DL5d). Firefight gate = the campaign map-id set.
- Completion comes ONLY from the win script (`won first=1 src=script counts=1`); restart/quit go through the forced game-end
  handler 0x35538 which is deliberately NOT observed any more (forced ends never count).
- Chapter titles: each `f_hud_chapter` calls the title evaluate twice (second with id 0); dedupe rule `post != pre && post != 0`,
  once per (load, map, id). Nightfall chapter store ids e3c, e3d, e3e.
- Auto-advance after a win goes through change_immediate `src=queue` (seen m10 -> m20, m30 -> m35).

## THE crash lesson (2026-12-05, fixed e9a55fa)
The first won hook detoured the tiny directly-called impl `game_won_impl` 0x59330. haloreach.dll is built with whole-program
register allocation: callers 0x1b0810 (`mov r10d,edx` .. call .. `mov ecx,r10d; jmp hs_return`) and 0x35538 (`and dword
[r10+1EABCh],0` after the call) keep **live values in volatile R10** across the call. Our C++ detour clobbered R10 -> corrupt HS
thread handle (crash in the HS type-cast table, haloreach+0x86ca6) and a wild 4-byte write (later heap crash in the NVIDIA
driver). Neither crash stack contained a HaloAP frame. Rule now enforced by gate `tools/shared/check_hook_callers.py`
(+ `x64_liveness.py`): never C++-detour a directly-called small impl; prefer HS-table/indirect entries; every hook must pass.

## DeathLink (DL5d, ADR-008 DL5 addendum)
Send: `unit_die` pre-hook, player unit only, scripted-kill flag guard, unreadable flag = never sent. Receive: shared gen3 HS
post channel (engine vtable slot 9, `gen3_post.*`). **Lone Wolf**: a death is held 10 s and sent only if the same mission is
still running (an end/win/quit/revert in the window drops it), so the scripted final death never sends (#32c).
Gen3 cannot see cutscenes: a DeathLink may land during one (#32a). Co-op held both ways. Not yet run in game.

## Skulls (research done, build SK1-SK5 pending)
No skull pickups exist in Reach. Items `96000 + bit` with a per-game mask; forcing is gated on the options before game_start.
Skull-run checks (start-and-win rule `S & W`): option `any_mission`, 14 locations, ids 600101..600114 (#28, #30 answered).

## Open
apworld row + 1.2.13 DeathLink requirement (no Reach enable option yet); co-op guest completion via net sync 0x18d128 no longer
observed (QUESTIONS #31); CE -> Reach -> CE round trip not yet playtested; hide-locked-missions UI (8.UI): Reach list logs
`Chapter tab setup complete, 0 allocs`, so the CE allocator hook never sees its rows.

## Peers
`../halo-ap-orchestrator/ROSTER.md`, `../halo3-expert` (shared gen3 layer), `../mcc-ap-expert`. Lessons in `LESSONS.md`.
