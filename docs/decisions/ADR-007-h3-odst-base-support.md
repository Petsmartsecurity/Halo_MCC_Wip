# ADR-007: Halo 3 base support as a layer shared with Halo 3: ODST

Status: **proposed** (draft from step 8.H3.B0, 2026-12-01; Opus QA and the user's confirmation of D1-D6 pending). Nothing here is built.
Research and evidence: `docs/research/h3-base-support.md` (tags V/H/R). Extends ADR-004 (Halo 2 base support) and ADR-006 (effects); ODST scoping `docs/research/odst-ap-design.md`.

## Context
User order 2026-12-01: Halo 3 becomes a full AP game first (missions as items/regions, locking, completion checks, cheap chapter checks), then kill checks, then effects. It must be a layer shared with ODST (same engine family); ODST-only parts (hub, beacons, audio logs, segments) stay isolated. Reach later, not blocked.
The DLL has no lock code outside CE (`ItemHandler` is CE-only), the launcher already accepts H2-shaped messages that no DLL sends, and 11 of 26 H3 signatures are unique in `halo3odst.dll` while the game-state ones (start, won, title, revert, actor_died) are not.

## Decisions
1. **IDs (ADR-004 scheme, game digit 3).** Mission n = MCC order 1..11, `B = 300000 + 1000*n`; `B` is both the `<mission> Access` item and the `<mission> Complete` location; chapter `B+10+k` (k = title order, 24 chapters); `B+21/22` reserved for skulls; skull items `93000..93999` reserved; effects stay the game-neutral `81xxx` slots; kill ids `1_000_000_000 + 3*10^7 + (100+n)*10^4 + k`. Append-only, hand-frozen (literal id table in a test, literal `K_ORDER`). ODST: digit 5, `500000 + 1000*n`, ODST-only types in blocks 80..89.
2. **Pool.** n=1 Arrival and n=11 Epilogue are cutscene-class: always playable, no Access item, no checks, n reserved (as The Heretic). Pool = 9 (n=2..10). Names are the MCC names (no "Access"/"Skull"/"Complete" in them).
3. **Goal.** `h3_enabled` (default off, EXPERIMENTAL), `h3_final_mission` (default Halo, n=10, or random). A game's final opens once every other pool mission of that game is complete. `goal_mode` per_game = every enabled game's final; one_final draws `goal_game` from the enabled games in fixed order [CE, H2, H3] (CE+H2 and single-game seeds draw exactly as today). Starting mission: existing draw with `h3_missions` appended last. slot_data additions `h3_enabled`, `h3_final_mission`; `goal_game` may be "H3". CE-only and H2-only seeds stay byte-identical (golden tests). With H3 enabled no effect slot is generated until H3 cells exist (ADR-006 completeness rule).
4. **apworld structure.** A per-game registry replaces the `final_mission`/`h2_final_mission`/`missions`/`h2_missions` attribute pairs; H3, then ODST, are rows plus generated data (`tools/shared/gen_apworld_missions.py`, one generator for H2/H3/ODST).
5. **Locking.** (a) Backstop in the DLL at pre-hook `main_game_change_immediate` (0x12e6d8 in halo3.dll; the funnel of every load path), not at `main_game_change`. Rule: campaign load of a locked pool mission. Action by config `h3_lock_mode` = `log` (default first playtest) / `quit` (CE-proven pause, teardown 0xD, resume sequence, injected through engine slot 3) / `null` (original called with NULL options). Quit-after-complete uses the same point so the engine's own next-map load is not followed. Fail open when the table was never filled or the lock hook is missing (and say so). (b) UI: the CE mission-select filter runs only when the last navigated game is CE; an H3 list filter is a separate optional step (R).
6. **Completion/chapters.** `game_won_impl` pre-read of `G[0xfb80]` gives once-per-start `MISSION_COMPLETE`; `cinematic_set_title_impl` gives `CHAPTER:<idx>`; `main_game_start` post-hook, return address 0x12ea63 only, gives `MISSION_LOAD` built from the map-id table (`levels\solo\<code>\<code>`; ODST `levels\atlas\...`). AP-side idempotence covers repeats from revert/restart.
7. **One family engine, per-game traits.** `gen3_engine` (generalised `h3_observe`) with a traits table (signatures, call-site offsets, struct constants, mission table, path format, optional extension hooks) stamped per game by template; H3 is the first instance, ODST a second table plus its ODST-only hooks (`pda_activate_beacon`, `game_level_advance`, hub completion). A game-neutral `MissionAccess` (keyed by game digit and n, CE ids decode to the same table) replaces `ItemHandler`'s CE-only core and serves 8.H2.7c too. Launcher `GameProgress` becomes table-driven; new messages `<TAG>_COMPLETED:` / `<TAG>_FINAL:` for non-CE games (CE lines unchanged); `ParseMissionLoad` and `GameOfLocation` learn H3/ODST.
8. **Reload.** MCC reloads game DLLs on every return to its menu: per-load flags reset on attach and detach; AP state lives outside the module.
9. **ODST later.** Hub: beacon and level-advance vetoes as extra hooks, quit-after-complete always on, never write the `gp_*` store; ODST signatures re-found in 8.ODST.2 (only plumbing signatures transfer).

## Consequences
- Build split B1 apworld (T2), B2 launcher + DLL (T2, full gate, Opus QA before packaging), B3 user playtest (lock mode log, then quit, then null probe). H3 minors m2, m3 (summariser), m4 (actor bound), m1 (filter gate) are fixed in B1-pre / B2.
- Seeds with `h3_enabled` stay behind `HALOAP_EXPERIMENTAL=1` until B3 passes and the launcher keys the goal per game.
- If upstream ships H3 with other ids, our seeds stay ours (same stance as ADR-004).

## Open (user)
D1 pool without Arrival/Epilogue; D2 mission name "Halo" vs "Halo (Halo 3)"; D3 default final Halo; D4 chapter checks always on; D5 first lock mode `log`; D6 stays experimental until B3.
**User answers (2026-12-01):** D1 yes; D2 **"Halo (Halo 3)"**; D3 yes; D4 **always on**; D5 **block from the first build** (not `log`: the
first playtest build refuses a locked load; which blocking mode, `quit` or `null`, follows the B0 QA's risk verdict); D6 yes.
D8 (QA B1 m3, user 2026-12-02): the mission name stays **"Crows Nest"** (no apostrophe), frozen.
D7 (from QA B0 M2): before the launcher has reported the player's items, **every Halo 3 mission counts as locked** (fail closed; nothing
can be earned out of logic), and no H3 check event is sent from a locked load. Blocking mode per QA M3: `null` on the queued path
0x12e584, keyed by return address (on 0x9e99c `null` reports "start failed" to MCC).

## D9 (user, 2026-12-02): after a win, always back to the menu
After the FIRST win in a pool mission the auto-advance that MCC queues right after `game_won` is ALWAYS refused (back to the MCC menu, `why=afterwin`): into an unlocked
mission, a locked one, or the Epilogue. The completion check is sent first, inside the win detour. Only the native queued path is touched (NULL); a win in Arrival/Epilogue
or in a seed without Halo 3 does not arm it. This is CE parity (`g_quitAfterComplete`). Test: `test_gen3_lock.cpp` `TestD9AlwaysMenuAfterWin`.

## As built in 8.H3.B2 (2026-12-02; supersedes d5/d6 wording where it differs)
- No `h3_lock_mode` config: the build blocks (D5). Queued path (caller 0x12e584, keyed by return address): the original is called with NULL. Any other path
  (checkpoint continue, unverified caller): the load finishes, is marked locked, and the CE quit sequence is injected through engine slot 3's original (worker tick or the next MCC message, 1.5 s settle). `log`/`quit`/`null` selection is gone; `observe_logging=off` removes the hooks and with them the lock.
- Fail closed (D7): until `H3_FINAL:` (or `H3_OFF:` for a seed without Halo 3) arrives every pool mission is locked; Arrival/Epilogue never. A locked load sends no `MISSION_LOAD`/`MISSION_COMPLETE`/`CHAPTER`; `Wants(H3)` is false in the launcher until the config is known.
- Win path (user session): MCC queues the next map immediately after `won`. The completion is sent inside the win detour, then the queued change is refused (locked next mission or quit-after-complete, pool wins only). Revert lines around a win are not deaths.
- One table: `tools/h3/gen_shared_missions.py` -> `HaloAP_Shared/shared/h3_map.h` (both sides); rules in `hooks/gen3_lock_logic.h` take a `Traits` row (ODST = another row + table). The apworld generator is `tools/shared/apworld_missions_gen.py` (not `gen_apworld_missions.py`).
- New launcher -> DLL lines: `H3_COMPLETED:<ns>`, `H3_FINAL:<n|0>`, `H3_OFF:`. DLL -> launcher: `MISSION_LOAD: path='levels\solo\<code>\<code>' diff=<n>` (also for Arrival/Epilogue, so `m_mission` follows), `MISSION_COMPLETE: <code>`, `CHAPTER:<idx>`.


## ODST addendum (8.ODST.R1 + QA, 2026-12-02; append-only, technical decisions, evidence `docs/research/odst-base-hooks.md`)
1. **Mission completion in ODST = `game_level_advance` impl (0x10b560, `(int id)`), not `game_won`.** Every campaign map ends through the shared `f_end_scene` -> `game_level_advance(scene_name)`; `game_won` runs only in the Epilogue (`end_mission`) and Firefight. Rule: the first call per load (per-load counter `n==1`, reset at a fresh `main_game_start`) in a pool map, current map from options/scenario, id = next level, sends `MISSION_COMPLETE`; Mombasa Streets Complete = id 0x4f4 in h100. D9 ("after a completion, always back to the menu") is armed by that call and uses the same queued-path NULL refusal at `change_immediate`. `G[0xFB04]` guards only the `game_won` evaluate.
2. **Firefight is excluded by the survival flag**, not by the mode byte: Firefight is mode 1 on the campaign map files with `G[0x173]` (= `opts[0x163]`) set. Every ODST gate (MISSION_LOAD, completion, D9, lock, beacon/gp/segment checks) requires `surv==0`; telemetry lines carry `surv=`.
3. **Hook plan (observe build):** one `ModuleObserver` for `halo3odst.dll`, 14 hooks (the H3 nine + `level_advance` 0x10b560, `gp_bit_set` 0x1c8164, `beacon_found` 0x1c8b9c, `audio_log` 0x1c8cbc, `segment` 0x1430f0) and 7 anchor patterns; log-only; detours forward every register (`game_won` evaluate takes `(short, u32, bool)`), `gp_bit_set` returns the original's value. Veto hooks (`pda_activate_beacon` 0x310584, `level_advance` for locked ids) come after the observe session and need their own ADR exception (they skip the original).
4. **Q19 = C (user 2026-12-02): the ODST hub (Mombasa Streets) has no Complete location** (pool of Complete locations = 8; id 502000 stays a reserved location gap, its Access item is kept); the hub exit `game_level_advance(l200)` (0x4f4) is therefore not a check.
