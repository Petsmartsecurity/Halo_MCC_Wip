# DL5b: DeathLink in Halo 2 (2026-12-06)

Design: ADR-008 DL5 addendum, `docs/research/deathlink-all-games.md` section 2. Gate `run-gates.ps1 -Fast`: all PASS (hook-symbols 112 signatures / 110 symbols, hook-callers 0 FAIL / 0 WARN, 58 hooked targets). Full gate runs once after DL5d.

## Built
- **Hook #11 `unit_die` 0x8f6a90** (byte pattern was already the `kUnitDiePattern` anchor; now `P_UNIT_DIE` is a hook, `kHookCount = P_CACHE`, `DetourUnitDie`). Pre-hook: reports the local player's death, then calls the original once with all five arguments (the fifth is a stack argument) and returns its result. In `check_hooks.py` SPECS and `data/halo2/h2_symbols.json`; `check_hook_callers.py` passes (2 direct sites).
- **Player identification:** players data array (global, anchor = `mov rcx,[rip]` at +0xF of the `players` list builder 0x7b8170, new non-hook pattern `kPlayersPattern`); first in-use element (used-bitmap, count bound capped at 16) with a unit handle (+0x2c != -1) is player 0 (`pr::FirstPlayerUnit`, pure and unit-tested on fake memory; same rule as the game's own `players` list).
- **Scripted-kill flag:** object header array (anchor = `mov rax,[rip]` at unit_die +0x2B), object body through the game's own lookup (the `E8` at unit_die +0x57, bytes of its target checked at install), flag word u16 at +0x10a; bit 0x20 (`unit_kill`) -> normalised to `ekf & 0x20` so the echo token / `DecideSend` / pipe / launcher are unchanged. `dmg_type` is logged only (`H2: ev=player_die`).
- **Gating:** in mission = new lock-free `EffectsH2Live()`; cutscene = guarded `[*cin + 10]` (anchor = `mov rax,[rip]` at +0x18 of cinematic_start evaluate 0x6f5420, new non-hook pattern `kCinematicPattern`; unreadable = held on receive / not sent on send); co-op: new `SendRule::Coop` (`h2::CoopHold`, deaths in co-op are not sent) and the existing receive hold.
- **Receive:** `HasReceivePath(H2) = true`; `DeathLinkTick` posts `kGenKillLine` through `H2PostHaloScript` (node free-list depth check = the existing `H2CanPost`); co-op also held in-line by `game_is_cooperative`.
- **Caps:** `DEATHLINK_CAPS game=h2` from the install line (`plr/obj/objfn/cin` anchor flags are on the install line too).
- Tests: `test_player_reads.cpp` (new native: all four games' players layouts, object-flag reads), `test_deathlink_logic` (coop rule, H2 receive path), `tests/test_deathlink_hooks.py` (hook shape; live: the three RIP anchors resolve to the research's globals 0xe80a28 / 0x18b7398 / 0x15f4928, object-body call and bytes). Baseline `h2_symbols.json` re-recorded.

## Decisions beyond the design
- A DeathLink kill post is not counted in the effects queue's 2-posts-per-tick budget; the free-list depth check (>= 16 of 32 nodes) protects MCC's own messages.
- `ModuleObserver::Pipe()` added so a detour can report on the observer's pipe.
- `observe_logging=0` still removes the H2 hooks (existing behaviour; unchanged): DeathLink send/receive in Halo 2 needs observe logging on (default). Same for the other observers.

## Not verified (needs the user playtest, R-checks)
R-x-1/2/3, R-H2-1..6 are runtime checks; nothing here ran the game. The `[deathlink] ev=player_death` and `H2: ev=player_die` lines record unit, dmg, flag word and co-op for them.
