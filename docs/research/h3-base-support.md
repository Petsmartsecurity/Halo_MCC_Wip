# Halo 3 base support, shared with ODST - design (step 8.H3.B0)

Date 2026-12-01. Static only: no game launch, nothing written to the MCC install, no DLL/map opened for writing, no AP connect, no source edited.
Tags: **V** verified (source named), **H** inferred from code/data shape, **R** needs the running game, **U** not looked at.
Ghidra projects `re-projects/halo3` and `re-projects/odst` exist; this step used one ODST decompile and one offline signature replay, nothing else new.
Builds on: `h3-scoping.md`, `h3-base-hooks.md`, `h3-kill-path.md`, `odst-ap-design.md`, ADR-004, ADR-006, stage reports `phase8-h3-1*`, `phase8-h3-2*`.
User order (2026-12-01): H3 as a full AP game (missions, locking, completion, cheap chapters) -> kill checks -> effects (ADR-006). Everything shared with ODST; ODST-only parts isolated. Reach is not designed here and is not blocked.

## 0. Findings that change earlier assumptions
| # | Finding | Tag / source |
|---|---|---|
| F1 | The DLL has **no Halo 2/3 mission-lock code at all**. `ItemHandler` (`item_handler.cpp`) is CE-only: `translateItemToMission` maps only ids 101000..110000; an H2/H3 Access item reaches it as "Unknown item". `isMissionAllowed` takes a CE index 0..9. | V `item_handler.cpp:62-95` |
| F2 | The launcher is ahead of the DLL: it already parses H2 `MISSION_LOAD/COMPLETE/CHAPTER`, has per-game goal flags and `H2_COMPLETED:`/`H2_FINAL:`, but **no H2 DLL code sends those messages** (H2 and H3 DLL sets only send `H2:`/`H3:` telemetry lines; `ap_bridge.cpp:209-217` is pass-through). The first emitter of this kind is therefore H3's (or H2's 8.H2.7c, same work). | V grep of `MISSION_LOAD/COMPLETE/CHAPTER:` in `HaloAP_DLL` (CE hooks only), `ap_bridge.cpp` |
| F3 | `ParseMissionLoad` only knows `levels\<code>` (CE) and `scenarios\solo\<code>` (H2). H3's path is `levels\solo\<code>\<code>` (V on disk, `h3-base-hooks.md` s3) and ODST's `levels\atlas\<code>\<code>`: the parser would return `solo` / `atlas` as the code. Needs a fix + test before any H3 `MISSION_LOAD`. | V `pipe_protocol.cpp:53-68` |
| F4 | `GameProgress::GameOfLocation` returns nullopt for digits 3..6 (comment says reserved). Release-on-finish (`Decide`, per_game, >=2 games) would silently skip H3 locations. | V `game_progress.h` |
| F5 | **11 of the 26 H3 signatures are unique in `halo3odst.dll` too**: `main_game_change_immediate` (ODST 0x14f228), `main_game_change_update` 0x14f084, `engine_slot3_shell_msg` 0xb9f8, `engine_slot9_string` 0xc61c, `CreateGameEngine` 0xc9d4, `shell_pump` 0xba78, `engine_slot2_start` 0xb950, `restart_handler` 0xc10c0, `pending_requests` 0xbf924, `scenario_load_check` 0xa84e8, `game_options_equal` 0x10a938. **15 miss**: `main_game_start`, `main_game_change`, `reset_map`, `load_map`, `difficulty`, `globals_valid`, `game_won_impl`, `title`, `ckpt_apply`, `revert_handler`, `actor_died`, `options_new`, `cache_header_load`, `event_packet_handler`, `return_to_menu`. So the engine/shell plumbing is shared bytes; the game-state functions moved. | V offline replay: `tools/shared/sigscan.py` logic over `data/halo3/h3_base_hooks.json` signatures against both DLLs (scratch script, read-only `rb`). Same function in ODST for the 11: **H** (prefix unique; ODST 0x14f228 decompile shows a different body shape: first call result stored, then `FUN_1801509bc(options)`, TLS callback loops - not matched to H3's "loading %s" body). |
| F6 | MCC reloads game DLLs on every return to the MCC menu (lesson 2026-11-29, user brief). Quit-to-menu after every mission (the CE model, and this design's lock model) therefore means **an unload + fresh load per mission**: all per-load state (quit flags, won/seen sets, anchors) must reset at attach/detach; AP state (unlocked set, completions) must live outside the module. | brief; `module_observer.h` header comment |
| F7 | QA 8.H3.2 m5 (stale MinHook entries) is **already fixed** in the shared observer (`MH_ForgetHook`, `module_observer.cpp:153,306`). m2, m3, m4 are still open (section 5). | V grep |

## 1. apworld (question 1)

### 1.1 Missions, names, IDs
Source `data/halo3/missions.json` (11 entries, MCC order, `legacy_map_id` 3005..3130, V `data/BuiltInData/Halo3.json`). ID policy = ADR-004/`constants.py`: game digit 3, `B = 300000 + 1000*n`, n = MCC order, **append-only, literal-frozen** (QA 8.H2.6 M3).

| n | Name (MCC) | Map code | Pool? | Access item = Complete loc id (B) | Chapters (title idx -> k, `B+10+k`) |
|---|---|---|---|---|---|
| 1 | Arrival | 005_intro | **no** (cutscene, always playable, no item/check, n reserved) | - | none used |
| 2 | Sierra 117 | 010_jungle | yes | 302000 | Walk It Off 302011, Charlie Foxtrot 302012, Quid Pro Quo 302013 |
| 3 | Crows Nest | 020_base | yes | 303000 | Know Your Role... 303011, Gift with Purchase 303012, Last One Out, Get the Lights 303013 |
| 4 | Tsavo Highway | 030_outskirts | yes | 304000 | Full Contact Safari 304011, The Broken Path 304012 |
| 5 | The Storm | 040_voi | yes | 305000 | Ghost Town 305011 (idx 0), Judgment 305012 (idx 2) |
| 6 | Floodgate | 050_floodvoi | yes | 306000 | It Followed Me Home, Shadow of Intent, Infinite Devil Machine (306011-13) |
| 7 | The Ark | 070_waste | yes | 307000 | Installation 00, Forward Unto Dawn, Real Men Don't Read Maps (307011-13) |
| 8 | The Covenant | 100_citadel | yes | 308000 | Trident, If You Want it Done Right..., Journey's End, Revelation (308011-14) |
| 9 | Cortana | 110_hc | yes | 309000 | Rampant, Nor Hell a Fury... (309011-12) |
| 10 | Halo | 120_halo | yes | 310000 | Full Circle, The Way the World Ends (310011-12) |
| 11 | Epilogue | 130_epilogue | **no** (cutscene) | - | none |
(V `missions.json`: 24 chapters, k in title order, `K_ORDER` empty in `tools/h3/build_missions.py:38` - freeze it as a literal at B1, with a literal id->name table in the test. The Storm's title idx 1 is excluded as an objective, so idx 2 is k=2.)

- Pool = 9 missions (n=2..10), the same rule as ADR-004 d2 (The Heretic). Reason: both entries have <=1 squad and a cutscene role (V `h3-scoping.md` s2); R: whether MCC lists them at all (observe session item 1).
- Names: no pool name contains "Access", "Skull" or "Complete" (`create_item_with_data` parses names; V by inspection of the 9 names). Collision check against CE/H2/ODST pools: none; the H3 mission named just "Halo" differs from CE's "Halo (CE)" but reads ambiguously in a 3-game slot. **Decision D2 below.**
- Item ids: Access item = `B` (as CE/H2). Skull items `93000..93999` reserved for H3 (ADR-004 amendment), none built (no `OnSkullClaimed` in halo3.dll, V `h3-scoping.md` s2.2). Effect slots stay game-neutral `81xxx` (ADR-006); H3 has no cells, so `effect_pool` drops every slot when `h3_enabled` is on (completeness rule, V `items.py:effect_pool`) - effect items silently fall back to plain `filler` in H3 seeds. Test it.
- Location ids: complete = `B`; chapter = `B+10+k`; `B+21/22` reserved for skulls. Kill ids (later step): `1_000_000_000 + 3*10^7 + (100+n)*10^4 + k` (ADR-001 s3 formula; needs the per-game generalisation of `kill_ids.py` already noted for ODST, `odst-ap-design.md` 4.5).
- Count: 8 `Complete` locations (the final has none, as CE/H2) + 24 chapters = **32**; 8 Access items (one precollected as the starting mission).
- Unique across the whole world: H3 ids 301xxx..311xxx collide with nothing (CE 1xxxxx, H2 2xxxxx, skull 9xxxx, effects 8xxxx, kill 1.0e9).

### 1.2 Regions, rules, options (mirror of H2)
| Piece | H3 |
|---|---|
| Regions | one per pool mission, `Menu -> <mission>` entrance (`regions.py` loops `LEVEL_DATA`; adding H3 rows is enough) |
| Rule | non-final: `Has("<M> Access")`; final: `HasAll(Access of every other H3 pool mission)` (`rules.py`, V) |
| Goal | `CanReachEntrance("Menu -> <final>")` per enabled game, `And`-ed (`goal.py`) |
| Options | `h3_enabled` (Toggle, default off, EXPERIMENTAL like `h2_enabled`: `generate_early` raises `OptionError` unless `HALOAP_EXPERIMENTAL=1`, visibility `spoiler` otherwise), `h3_final_mission` (Choice: values 2..10 = n, default 10 Halo, `random_choice` = 12). No separate starting-mission option: the existing draw over "every enabled game's non-final missions" just gets `h3_missions` appended **last** (keeps CE/H2 seeds byte-identical). |
| slot_data (append-only) | `h3_enabled` (int), `h3_final_mission` (str, "" = off / not the goal) ; `goal_game` may now be "H3". A seed without them reads as H3 off. |
| goal_mode | `per_game`: goal = every enabled game's final. `one_final`: `goal_game = random.choice(enabled in fixed order [CE,H2,H3])` - with exactly CE+H2 the list and draw equal today's `random.choice(["CE","H2"])`, with one game no draw (V `generate_early.py` logic; keep both facts under test: `ce_golden`, `test_goal_mode`). The demoted games' finals become ordinary missions (`world.<game>_missions = all`). |
| UT | add `h3_enabled` to `PASSTHROUGH_OPTIONS`; `h3_final_mission`, `goal_game`, `starting_mission` come from slot as H2 does. Keep the "draws still run, results discarded" rule so RNG stays aligned. |

Structural change (B1, T2): replace the per-game attributes (`final_mission`, `h2_final_mission`, `missions`, `h2_missions`, tuples `finals = (a, b)` in `rules/locations/items/goal`) by one registry, so H3 and ODST are rows:
`GAMES = {"CE": GameDef(opt_enabled, opt_final, pool_names, final_attr...), "H2": ..., "H3": ...}`; `world.finals[g]`, `world.pool[g]`; keep the old names as read-only properties for `slot_data` and tests. CE-only and H2-only output must stay byte-identical (`ce_golden.json`, `test_halo2.py`, `test_goal_mode.py`).

### 1.3 How ODST slots in later
Row `ODST` in the registry, digit 5, `B = 500000 + 1000*n`, `data/odst_location_data.py` from `data/odst/missions.json` via the same shared generator; options `odst_enabled`, `odst_final_mission` (default Coastal Highway); pool 9 (hub + 6 flashbacks + Data Hive + Coastal Highway; Prepare to Drop and Epilogue excluded, `odst-ap-design.md` 4.1). ODST-only location types (beacons 6, audio logs 30, segments 72; type blocks 80..89) are extra generated tables **only the ODST row has**; everything else (regions, rules, goal, items, slot_data keys `odst_*`) is data. Names clash to avoid: ODST "Epilogue" duplicates H3's (both excluded from pools, keep them out of `LEVEL_DATA`), hub is "Mombasa Streets". Hub flashback ordering is not modelled (mission select is the entry, `odst-ap-design.md` 4.2 last bullet).

## 2. Locking (question 2)

### 2.1 What exists
| Mechanism | Scope | How it works | Source |
|---|---|---|---|
| CE mission-select filter | CE list only (by accident also any list with `screenId>18`) | `DetourAllocItem` counts `handleArrayMessage` allocs, item `n = alloc/2`; locked CE mission's second alloc sets a flag and `DetourAddItem` drops the widget. Re-runs unfiltered if total allocs `<=8` or `>20`. | V `mission_select_block.cpp:491-606` |
| CE load fallback | CE | `DetourBeginMissionLoad` loads anyway, sets `g_quitLockedMission`; the next slot-3 shell message from MCC is replaced by pause(0)/teardown(0xD)/resume(1) | V `mission_load.cpp:139-165`, `shell_command.cpp:55-70` |
| CE quit-after-complete | CE | `game_won` detour sets `g_quitAfterComplete`; the slot-3 message that would "load next mission" is replaced by the same quit sequence | V `mission_complete.cpp:63-72`, `shell_command.cpp:40-53` |
| H2 | - | ADR-004 d4: "refused the way CE's fallback does it" - specified, **not built** (8.H2.7c/8.H2.8 open); no H2 filter, no H2 lock | V PLAN, grep |
| H3 | - | observe only; nothing locks | V `h3_observe.cpp` |

PLAN item 2 note (V, QA 8.H3.2 m1): H3 has 11 entries -> 22 allocs -> unfiltered; **if MCC lists 10** (20 allocs) the CE filter applies CE locks to H3 and hides H3 missions. ODST's list is 11 (V `Halo3ODST.json`); Reach's 10 are not safe.
New finding: `DetourMenuNav` already sees the clicked game button label (`IsGameTitle`: contains "HALO"), the natural signal for "which game's list is this". R: exact label strings (console `[nav] Button:` lines).

### 2.2 H3 design: two layers, backstop first
1. **Backstop in the DLL (B2, mandatory).** A locked H3 mission must not be playable.
   - Lock point: pre-hook `main_game_change_immediate` 0x12e6d8 (already hooked by the observe set as `change`). It catches **every** load path (session start, queued next map, checkpoint continue, return-to-menu paths): V, the three direct callers are 0x12e584, 0x9e99c, 0x12f640 (QA 8.H3.2). This makes the open H3-1 minor "classify the 7 callers of `main_game_change` 0x12e4fc" **unnecessary** (we do not lock there); do not hook 0x12e4fc for locking.
   - Decision rule at the pre-hook: `opts != NULL && mode == 1 && campaign == 1 && table.locked(game=H3, n = missionOf(opts+0x40))` (cutscene n=1/11 never locked).
   - Action, selectable by a config value `h3_lock_mode`: **`log`** (print + `H3:` line `lock=would`, load proceeds; default in the first playtest), **`quit`** (CE-proven sequence: after the load completes, push messages 0, 0xD, 1 through engine slot-3's original; **H**: pump 0xb468 has real handlers for 0xD in campaign, V `h3-base-hooks.md` 7.2; unlike CE the injection can come from our worker thread because slot 3 is a lock-free SLIST push (V decompile 7.1), so it needs no incoming MCC message; **R** whether the pump then returns MCC to its menu cleanly), **`null`** (call the original with `opts = NULL`: engine does "return to menu", host event 10; **R**, may show MCC an error state, h3-base-hooks 7.4 A/B).
   - Order of preference after the session: `quit` (known CE behaviour, loads first = costs time) vs `null` (earlier, no wasted load). Decide with the observe + probe data; ship the other as fallback.
2. **Mission-select UI (B2.5, T2, can follow).** Skip the CE filter unless the last navigated game is CE (`g_selectedGame` from the nav label); with that, H3's and ODST's lists are untouched (fixes m1 for all later games including Reach). A real H3 list filter (hide locked) needs the same widget path with a per-game index table: **R/U** (does the H3 list use the same `handleArrayMessage` pattern with 1 or 2 allocs per row; 11 rows). Keep it a separate optional step like 8.H2.8.

Quit after complete (needed or the player rolls into a locked next mission): `game_won` first=1 -> set `quitAfterComplete`; the engine queues the next map itself (0x12ebc4 asks the host, V) so the consumer is the same `change_immediate` pre-hook: if flag set and `opts != NULL` -> `quit`/`null` action (V target: 0x12ebc4 -> 0x12e4fc -> queue -> 0x12e584 -> 0x12e6d8). R: what is queued after 010..110 and after 120_halo / Epilogue.

### 2.3 Reload hazards (F6)
- Flags `quitAfterComplete`, `quitLocked`, the per-load `wonSeen` and the pending quit injection live in the module state and are cleared in `Attach` and in `Uninstall`/`ForgetModule` (the QA'd H2/H3 lifecycle already forgets hooks per unload); a flag left set across an unload would quit the next mission at once.
- The access table (unlocked set, completions, finals) lives in the launcher-fed DLL singleton, not per module, and survives reloads; it is filled by `ITEM_RECIVED`, `COMPLETED:`, `H3_COMPLETED:`, `H3_FINAL:` which can arrive **before or after** halo3.dll appears. Default when the table has never been filled (launcher not yet connected / seed not H3): **do not lock** (fail open, log once) - an H3-off seed must never lock H3. When the seed has `h3_enabled` but the lock hook failed to install: fail open, print and tell the launcher (`H3: ev=lock_unavailable`) so the user sees it.
- Install order: observer `Attach` happens on the ~100 ms tick after the module appears; a load faster than that is possible only for "continue/quickstart". R: time between DLL appearance and first `start` in telemetry (`seq`/`tick` fields).
- Each reload re-resolves signatures; the global engine pointer, `_tls_index`, scenario pointer move with the base (anchors are derived per attach, V `h3-base-hooks.md` 8).

### 2.4 Needs RE / runtime
| Item | Static now | Needs |
|---|---|---|
| Locked-load behaviour of `change_immediate(NULL)` and the quit sequence in H3 | decompile only (H) | runtime probe, `h3_lock_mode` |
| Which messages MCC sends H3's slot 3 at load | none | observe session item 8 |
| Mission-select list: 11 rows? allocs per row? `[nav] Button:` labels | none | observe session |
| ODST hub | see 2.5 | ODST static RE (8.ODST.2) |

### 2.5 What ODST's hub changes
(All H/R; source `odst-ap-design.md` 3, 4.2.) The hub (h100, n=2) is a pool mission that contains the doors to six others. (a) The `change_immediate` pre-hook lock still catches hub -> flashback and hub -> l200, but refusing there ejects the player from the hub run; the nicer layer is a **veto in script functions** `pda_activate_beacon` 0x22bb30 (beacon never lights) and `game_level_advance` 0x2267ac/impl 0x10b560 for locked targets, implemented as extra `ODST-only` hooks on the same family engine. (b) Flashbacks end with `game_won` and the engine, not a script, picks the next map (ODST `game_won` evaluate 0x2267d4 is a 378-byte handler, not a stub, V `odst-ap-design.md` 7): quit-after-complete therefore **always applies** in ODST and also removes the "return to the hub while the hub is locked" problem. (c) Hub completion is `game_level_advance("l200")`, not `game_won` (H). (d) Do not write the `gp_*` progress store (risk to real saves, odst-ap-design risk 2).

## 3. Completion and chapter checks (question 3)

| Check | Hook (V = RVA verified in `h3-base-hooks.md`/QA) | Message | Once-only guarantee | Revert / restart |
|---|---|---|---|---|
| Mission complete | `game_won_impl` 0xf053c, **pre-read `G[0xfb80]`**; send only when it was 0, mode 1 (already `first=1` in the observe build) | `MISSION_COMPLETE: <code>` (code = path tail built from the id table) | Function is not once-only (two callers: script eval 0x1f2f7c, event handler 0x1c840 type 2, V); byte `G[0xfb80]` is set by the first call and cleared at every `game_start` (V 0xee828). AP side idempotent: `SendLocation` + pending file; goal = persisted per-game flag (`GOAL:H3`) | Revert restores state (0x9eac0) and does not re-enter `game_won` (H); restart = `map_reset` -> `main_game_start` ret 0x12e487 clears the byte, a second win re-sends (harmless). R: `end_segment`'s own `map_reset` timing in each map (script scan: every map has exactly one). |
| Chapter | `cinematic_set_title_impl` 0x189114 `(ushort idx, float)` | `CHAPTER:<idx>` | Not once-only in the engine (a revert/restart replays the script); AP dedupes, and the launcher resolves `(code, idx)` -> id via a generated table, variant indices share a chapter (H2 shape) | Replays are harmless; R: whether titles fire during a map reset (observe item 6). |
| Mission identity | `main_game_start` post-hook, **ret 0x12ea63 only** (fresh load or checkpoint continue; ret 0x12e487 = reset, log only) | `MISSION_LOAD: path='levels\solo\<code>\<code>'` built from `opts+0x40` via the id table (not the path text, which is R) | repeated loads are tolerated by the launcher; it resets the per-run kill count on every MISSION_LOAD, so the **kill step** must tell a continue from a new run (`src=checkpoint` is known from the `change` pre-hook, QA m3) | map reset keeps `m_mission` |

Details to build in (all small): (1) the launcher clears `m_mission` on COMPLETE, so a `CHAPTER` or `COMPLETE` after a stale clear logs "didn't find mission" (existing path); (2) 005_intro / 130_epilogue produce `game_won` with an unknown code: add them to the code table as known non-pool (no stderr noise, no check); (3) co-op: both launchers share a slot, duplicates are idempotent (QUESTIONS #18); (4) the final mission `120_halo` completion is the goal event: `OnMissionComplete` -> `SetGoalReached("H3")` (needs the Game enum row).

Chapter checks are "cheap": the hook exists and is QA'd, the table is data (24 rows), generation is the H2 generator. Include them in B1/B2 (default on, no option, as H2).

## 4. The shared H3/ODST layer (question 4)

### 4.1 What is common (V: same bytes in both DLLs, F5; H: same semantics)
| Layer | Common | ODST delta |
|---|---|---|
| Cache/maps | `tools/h3/maplib.py` (`index_bits=17`), `enum_actors`, `build_missions` Scenario | other scnr offsets (squads 0x6C B), `tools/odst/*` exist |
| Engine plumbing | `CreateGameEngine`, slot 2/3/9, pump, `restart_handler`, `change_immediate`, `change_update`, `pending_requests`, `game_options_equal`: 11 unique shared signatures (F5) | RVAs differ; re-run `check_hooks` SPEC per game |
| Game-state hooks | `main_game_start`, `game_won`, `title`, `revert`, `actor_died`: **signatures miss in ODST** | ODST `game_won` is a 378 B campaign handler; re-find `main_game_start` (callers of 0x14f228 / `FUN_1801509bc`), `title` evaluate 0x225b04, `actor_died`, `revert`: ODST RE (8.ODST.2) |
| Options struct, TLS, G offsets | H3 values (V) | **U** for ODST: assume nothing, pin by bytes before use |
| Pipe / launcher | the whole launcher side (tables, goal, pending, chapter lookup) is table-driven | extra hub/beacon/audio/segment events |
| Locking | `change_immediate` pre-hook rule | script-function vetoes (2.5) |

### 4.2 Code structure (B2)
- **DLL: one family engine, per-game traits.** New `hooks/gen3_engine.{h,cpp}` + `hooks/gen3_logic.h` (pure, native-tested) = today's `h3_observe*` generalised. A `Gen3Game` traits struct carries: tag (`"H3"`/`"ODST"`), dll name, signature strings + pattern names (per role), call-site offsets (`kStartFromChangeCall`...), struct constants (`kOpts*`, `kG*`, actor stride), the mission table `{legacy_map_id, code, n, kind: cutscene|normal|hub}`, path format (`levels\solo\` / `levels\atlas\`), and optional **extension hooks** (a short list of `{name, signature, detour}` for ODST-only script functions). Detours have no context argument, so stamp them with `template <int kGame>` (static per-game state, one `ObserverSpec` per game, as the current H2/H3 files each own one). `h3_observe.cpp` becomes the H3 traits file; behaviour of the observe telemetry stays byte-identical (covered by `test_h3_observe.cpp/.py`, a T1-style refactor inside T2 step B2).
- **Access/lock table (new, game-neutral):** replace `ItemHandler`'s CE-only core by `MissionAccess` keyed `(gameDigit, n)`: `addItem(id)` decodes `id/100000 = digit`, `(id%100000)/1000 = n` for ids with `id%1000==0` (CE ids decode to the same table: CE behaviour byte-identical, tested), `setCompleted(game, set)`, `setFinal(game, n)`, `isAllowed(game, n)`; CE keeps `isMissionAllowed(idx)` as a wrapper for the UI filter. This is the same code 8.H2.7c needs; do it once.
- **Launcher:** `GameProgress` already has the right shape; generalise `Game {CE,H2}` to a table of `GameInfo{tag, digit, missions[], chapters[], enabledKey, finalKey}` filled by generated headers `Data/h3_map.h` (from `tools/shared/gen_launcher_missions.py --game h3`, lifted from `tools/h2/`) ; `DllMessages` emits `<TAG>_COMPLETED:` / `<TAG>_FINAL:` for each enabled non-CE game (CE lines unchanged); `ParseMissionLoad` learns `levels\solo\` and `levels\atlas\` (checked before the CE `levels\` marker); `GameOfLocation` returns H3 for digit 3.
- **Generators/tests:** `tools/shared/gen_apworld_missions.py` and `gen_launcher_missions.py` (config per game) replace the h2-only scripts (REGISTRY promotion rule; ponytail finding 10), gates `h3-missions`, frozen id table tests.
- **Gate rule:** every new signature goes into `check_hooks.py` `SPECS` for its file; ODST gets its own `SPECS` row and `data/odst/odst_base_hooks.json` later.

## 5. What must happen before building (question 5)

### 5.1 The pending observe session (user, `docs/PLAYTEST.md` "Halo 3 observe-only session") must show
| # | Observation (telemetry/console) | Decides |
|---|---|---|
| 1 | Mission list shows how many rows (11?); console `... not the CE mission list, re-running unfiltered`; copy the `[nav] Button:` lines (game labels) | m1 fix design (selected-game gate), pool vs cutscene entries, whether UI lock is feasible |
| 2 | 9 `[h3] hook ... installed` lines, none "not found/ambiguous/failed" | signature health on the shipped build |
| 3 | `start kind=load` ret value, `scn=` ids == `map=`; `path` tail text | `MISSION_LOAD` construction (id table is fine either way) |
| 4 | Easy + Legendary starts: `diff` vs `gdiff` | difficulty order (kill basis later) |
| 5 | `won first=1` exactly once per mission; the `change`/`start` that follows a win (map id, src); what follows 120_halo and the epilogue | quit-after-complete placement; goal event |
| 6 | `title idx` order vs `missions.json` (24 rows), also during map reset / revert | chapter table; k freeze |
| 7 | revert / restart / `map_reset` of `end_segment` timing, quit-to-menu sequence (`change quit=1`, shell 0xD) | revert/restart rules, lock action |
| 8 | shell message ids and thread ids (game thread vs slot-3 thread) | quit injector thread safety |
| 9 | **Return to the MCC menu and start another mission**: `[h3] hook installed` repeats, `attach` seq restarts, no stale-hook warnings, base address change | reload behaviour (F6) |
| 10 | actor lines without `salt=bad` (also for the kill step) | kill layout |
| 11 | Time from `halo3.dll` appearing to first `start` | install-order risk |
Not needed from this session: ODST (separate observe build, 8.ODST.5).

### 5.2 H3 minors to fix before building
| Minor | State | Fix | Tier / where |
|---|---|---|---|
| QA 8.H3.2 m2 summariser counts checkpoint continues twice | open (V `summarize_telemetry.py:93,110`) | book the next `start kind=load` as the continue only | T1, B1-pre |
| m3 erase totals stop at 400/start | open | report `max(cnt)` per start; label shell as "lines" | T1, B1-pre |
| m4 actor element read unbounded | open (V `DataElement` has no cap) | cap `idx` (e.g. 2048) or read array max | T1 inside B2 (touches the file anyway) |
| m5 stale MinHook entries | **fixed** (F7); keep a test: reload twice, no `ALREADY_CREATED` | - | verify in B3 item 9 |
| m1 CE filter hides H3 rows if MCC lists 10 | open | selected-game gate (2.2 layer 2) | T2, B2.5 |
| H3-1: code-13 pre-load host notify | doc only | add 13 to section 7.3 of `h3-base-hooks.md`; optional telemetry marker | T1 doc |
| H3-1: classify 7 callers of 0x12e4fc | **dropped** (lock point is 0x12e6d8, 2.2) | note in the doc | - |
| H3-1: checkpoint continue = fresh load | known | lock applies to it too; kill step distinguishes by `src` | design (3) |

## 6. Proposed build split (question 6)
Tier rule (orchestrator skill): IDs/slot_data/launcher/pipe and the first behaviour-changing code in the game are T2 (Opus QA before anything ships); data rows and byte-identical refactors are T1. Gates: `-Fast` per change; the **full** gate for any C++/packaging change (B2 and later).

| Step | Content | Tier | Tests / gates | Done when |
|---|---|---|---|---|
| **B1-pre** | m2, m3 summariser fixes + tests; freeze `K_ORDER` literal; `tools/shared/gen_apworld_missions.py` + `gen_launcher_missions.py` lifted from h2 (H2 output byte-identical) | T1 | `tests/test_h3_telemetry_summary.py`, `tests/test_gen_apworld_missions.py`, gates `h2-missions` unchanged | gates PASS |
| **B1 apworld** | `halo3_location_data.py` (generated), literal frozen id table test; registry refactor; `h3_enabled`/`h3_final_mission`; regions/rules/items/locations/goal; `generate_early` 3-game goal draw; slot_data/UT passthrough; EXPERIMENTAL gate | **T2** | new `test_halo3.py` (mirror `test_halo2.py`), `test_goal_mode` over {CE,H2,H3} combos, id uniqueness across games, data-package names, `effect_items` with H3 = filler only, `ce_golden` + every H2 test unchanged, WorldTestBase fill/reach, seeded generation with `HALOAP_EXPERIMENTAL=1`; gates `apworld-tests`, `h3-missions`, `-Fast` | Opus QA GO; CE-only and H2-only seeds byte-identical |
| **B2.1 launcher** | Game table, `Data/h3_map.h`, `ParseMissionLoad` (F3), `GameOfLocation` (F4), `H3_COMPLETED`/`H3_FINAL`, chapter lookup, `GOAL:H3` flag, 005/130 as known non-pool | T2 | native tests (`test_pipe_protocol`, game_progress incl. three-game `Decide`/goal), `mod-build` | tests PASS |
| **B2.2 DLL engine refactor** | `h3_observe` -> `gen3_engine` + H3 traits, telemetry byte-identical | T1 (refactor) | `test_h3_observe.cpp/.py` unchanged, `check_hooks` SPECS | identical output |
| **B2.3 DLL base events** | `MISSION_LOAD/COMPLETE/CHAPTER` from the existing detours; once-only `first`; reset handling; state reset on attach/detach | **T2** | native logic tests (won dedupe, reset vs load, reload reset), synthetic-log replay | tests PASS |
| **B2.4 DLL access + lock** | `MissionAccess`, `h3_lock_mode` log/quit/null, quit injector, quit-after-complete, fail-open rules, m4 cap | **T2** | native tests (decode table = CE identical, lock rule truth table, flags cleared on detach), full gate | full gate PASS |
| **B2.5 UI filter gate** | selected-game gate for the CE filter (fixes m1, ODST/Reach safe) | T2 | pattern gate; native test of the gate logic | full gate PASS |
| **QA** | Opus review of B2 (first behaviour code) before packaging | T2 | stage report | GO |
| **B3 playtest** | package (`package-playtest.ps1`) with an H3 seed (`HALOAP_EXPERIMENTAL=1` playtest seed script); user session 1 = `h3_lock_mode=log` + completes + chapters on a throwaway local room; session 2 = `quit` then `null` probe | user + T1 analysis | summariser extended (lock decisions, sends), checklist in `PLAYTEST.md` | each R in 2.4 answered; goal reached on a local seed |
After B3: 8.H3.K kills (scan basis, allegiance hostility, `kill_ids` per-game), 8.H3.FX effects column (`h3` cells + `EFFECT_SUPPORT`), then ODST rows per section 1.3/4.

## 7. Open decisions (defaults proposed, user to confirm)
| # | Decision | Default |
|---|---|---|
| D1 | Pool excludes Arrival and Epilogue (always playable, no checks) | yes |
| D2 | Mission name for n=10: "Halo" (MCC) vs "Halo (Halo 3)" to avoid confusion with CE's "Halo (CE)"; frozen at first release | keep MCC name "Halo" unless you object |
| D3 | `h3_final_mission` default | Halo (n=10) |
| D4 | Chapter checks always on (24, no option) | yes |
| D5 | First playtest lock mode | `log`, then `quit`, `null` probe |
| D6 | H3 stays `HALOAP_EXPERIMENTAL` until B3 passes (and the launcher keys the goal per game: QA 8.H2.6 M1) | yes |

## 8. Doubt pass (what I tried to disprove)
- "ODST shares H3 hooks": only plumbing (11/26 signatures); the game-state functions all miss (F5). The ODST shared layer is traits + data, not shared signatures.
- "Lock at 0x12e4fc": rejected (7 callers, QA m2); 0x12e6d8 is the funnel (3 callers).
- "Worker thread can inject shell messages": H only (SLIST push); R. Fallback is CE's intercept-next-message method.
- "`MISSION_LOAD` on every `kind=load` is right": a checkpoint continue is also kind=load (QA m3); fine for base support, wrong for per-run kill counts later.
- Weakest claims: pool/cutscene entries visible in MCC (R), `quit`/`null` behaviour (R), ODST function equivalence for the 11 hits (H), H3 `title` firing semantics on reset (R).
