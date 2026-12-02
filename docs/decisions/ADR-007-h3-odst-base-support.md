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
