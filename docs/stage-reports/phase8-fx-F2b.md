# PLAN 8.FX F2b: timed skulls, CE cells (T2, Opus QA next)

Scope: CE only (no H2 cells: they wait for the H2 in-mission / co-op wiring, F3). Spec: ADR-006 6, `docs/research/timed-skulls.md`, QA `phase8-fx-F2a-qa.md`.

## Built
- `hooks/skull_live_logic.h` (pure): `kSkulls` (name, CE array index, engine global suffix), `ParseSkullCommand`, `SkullBook` (the restore rule).
- `hooks/skull_live.{h,cpp}`: array resolved by the unique signature of the skull query 0xb220a8 (disp32 of its last load; `lea rsi` must be the image base; array must sit in writable data); post-observer MinHook on the game-start apply 0x835e0 (a counter). Store = `InterlockedExchange8` under SEH, module identity re-checked right before each write, first write logs thread / array / module / the query's off-switch (QA m4, m6).
- `effects.cpp`: `skull:` commands never reach `PostHaloScript`; Applied / Owned -> ack, NotReady -> held (`Failed`), Unsupported -> `EFFECT_SKIPPED`. `EffectsSetInMission` restores on every teardown, complete and mission load (m3); `EffectsOnHalo1Gone` (from `UninstallHalo1Hooks`) drops records and `UninstallSkullLive` zeroes the instance first.
- Slots 81014 Grunt Birthday Party (good, 30 s), 81108 Famine, 81109 Black Eye, 81110 Catch (30 s), 81112 Blind (20 s), trap flags per the brief; groups `skull_<name>`; every cell has `skull:<name>:off`. No 81111. apworld rows (weights 1 / 2 / 2 / 2 / 2), `EFFECT_SUPPORT` `{"CE"}`.

## QA fixes
- M1 unload: records dropped, nothing written (instance check; tests). M2: prior read only after a game-start apply seen since this load (`SkullLiveMarkMissionLoad`). M3: `:off` and the deferred next-mission undo write only for our own record; owned skulls never switched off. M4: `coopHold` is still unset (comment in `effect_queue.h` / `effects.cpp` / ADR-006 amendment); CE co-op is unsupported by the mod, H2 wiring is F3.
- m2 (apply while ours re-stores 1 without re-read), m3, m4, m5, m6, m8 handled; m1 / m7 are H2 items.
- 81012 stays `cheat_infinite_ammo` (comment in `effect_table.h` points at check R1).

## Gates / tests
- `effect-natives` now also pins both skull signatures, the array RVA 0x1c421b8 and every kSkulls row against the engine's `debug_ice_cream_flavor_status_<name>` global (`data/h1/effect_natives.json` rebaselined, additive). `effect-commands` checks skull rows (name, `:off` undo, group, global). `hook-symbols` covers the new signatures.
- Native: `test_skull_live.cpp` (parse, table, owned, M1/M2/M3, merge, mission change, availability, queue). Python: `TestSkullRows`, `TestTimedSkulls`. `ce_golden`: effect_items-off cases byte-identical; only the 18 `effects_*` cases recaptured (the pool grew).
- Full gate: see the final line of the run (all PASS required).

## Playtest checks (you run them; research section 7)
1. R1: apply 81012 and fire for 30 s (expect nothing if the research is right); then decide whether to switch it to `skull:bandana`.
2. Each of the five: effect visible inside the window (Blind HUD gone, Black Eye, Famine ammo on a new weapon, Catch, Grunt party) and gone at expiry; log `[skull-live] first write` and `[effects] applied`.
3. Owned: start a mission with Blind on in the MCC menu, apply the Blind trap: stays on after expiry; log says "already on".
4. Locked: skullsanity forced/locked skull, apply, expiry: back off.
5. Quit / complete / restart with a timed skull running: next start has none (log `skull(s) restored`).
6. Revert (die): does the skull persist, vanish, or outlast the timer? Slow load: item must wait ("waits for the game-start skull apply").
7. Score screen / achievements and a skull pickup (one `LOCATION_CHECKED`) unaffected.

## QA fixes (phase8-fx-F2b-qa.md, verdict GO)
- m1: `UninstallSkullLive()` is a no-op (returns false) while the same halo1 module is still mapped, so an engine-object reinstall neither resets the start-apply state nor leaves the hook off during the re-scan; only a gone/replaced module uninstalls (returns true, then `EffectsOnHalo1Gone` drops records, nothing written). Also fixes m6 (records survive a same-module reinstall).
- m2: new pure `fx::StartGate`: `SkullLiveMarkMissionLoad(campaign)` (from `DetourBeginMissionLoad`, campaign = path maps to a mission) arms it; applies outside an armed start (the main-menu start) are counted as ignored and never make "seen". Each load logs the ignored count; the first write logs the applies since the load. Tests in `test_skull_live.cpp`. Residual: a ui apply BETWEEN a campaign load and its level cannot be told apart (the count shows it).
- m4 detour is `void()`; m5 `g_array` snapshotted once per read/write; m7 a failed `:off` write is logged loudly (record still cleared, no retry); m8 gate pins SIB `33` (`mov al,[rbx+rsi+disp32]`). m3 stays documented: playtest check 5 must also watch for "waits for the game-start skull apply" after Restart Mission.

## Playtest results (user, 2026-11-29)
- R1: `(set cheat_infinite_ammo true)` did nothing in CE -> 81012 is `skull:bandana` (commit 20de780).
- Checks 2 (Blind, Black Eye, Grunt Birthday Party seen; Famine / Catch not fully verified), 3 (owned Blind stays on), 5 (no skull after
  quit / restart) and 6 (death revert) pass after the install-order fix (20de780: InstallSkullLive before the mission-load hook; a halo1.dll
  reload during a mission start had disarmed the game-start gate, so every skull item waited forever).
- Known limit: Blind toggled mid-mission hides the HUD but leaves the first-person arms and weapon floating (the model hide is applied at load).
- Open: Bandana in CE applied (telemetry index 24) but the HUD was hidden by an owned Blind; whether reserve ammo / grenades stayed full is unverified.
- Launcher: pressing Enter in the launcher console shuts it down mid-game and the shutdown aborted (0xc0000409); not fixed (follow-up).
