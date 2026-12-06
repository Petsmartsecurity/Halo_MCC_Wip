# DL5c: DeathLink in Halo 3 and Halo 3: ODST (2026-12-06)

Design: ADR-008 DL5 addendum, `docs/research/deathlink-all-games.md` sections 3-4, QUESTIONS #32 defaults. Gate `run-gates.ps1 -Fast`: all PASS (hook-symbols 112 / 110, hook-callers 0 FAIL / 0 WARN, 60 hooked targets).

## Built
- **Hooks:** `unit_die` H3 0x354f70 (hook #10) and ODST 0x399750 (hook #15 of 16). The existing `kUnitDiePattern` byte patterns moved into the hook table (`P_UNIT_DIE` right before `P_RESET_MAP`, enum / `kPatName` / `kPatText` / `kDetours` / `check_hooks.py` SPECS reordered; baselines unchanged). Detour = pre-hook: `DeathLinkGen3UnitDie` (reads only), then the original with all five argument registers, once, result returned.
- **Player and flag reads (shared, `player_reads_logic.h`, native-tested on fake memory):** players array `tls[0x10]` (stride 0x2f8 / 0x418, unit +0x28, first in-use element with a unit); object flag word through the tls object header table (H3 `tls[0x38]` +0x110, ODST `tls[0x20]` +0x104, 0x40 = `unit_kill` -> normalised to `ekf & 0x20`). Co-op: send held when more than one player element is in use or the count is unreadable (receive held in-line by `game_is_cooperative`).
- **Live state (`DeathLinkSetLive`):** a start Load in a campaign mission of the game (mode 1, campaign id, H3: map in the mission table and not a locked load; ODST: `surv == 0` so Firefight is never live; hub and flashbacks are ordinary campaign maps, #32 b: hub deaths send) makes it live; a start Reset (revert / restart) keeps it; every `change_immediate`, the first `game_won` (H3) / any `level_advance` or first `game_won` (ODST), host shell messages 2 / 0xD and attach / detach clear it; after a win the live flag stays off until the next Load (deaths after the end and the revert after it are not sent). Attach-late marks the running mission live. Settle 8 s and the mission epoch drop a kill queued before a load or game switch (`game_changed` / `mission_changed`).
- **Receive:** `HasReceivePath` true for H3 and ODST: the kill line `kGenKillLine` goes through `Gen3PostHaloScript` (DL5a channel; `g_engine` from the slot-3 detours); cutscenes accepted per #32 a (`CutsceneWithoutNative` = 0), to be measured (R-G3-5).
- **Caps:** `DEATHLINK_CAPS game=h3` / `game=odst` from the install line (send/recv = TLS index resolved; the post channel itself is verified per post and prints its verdict).
- Tests: `test_deathlink_logic` (receive path per game, a post per game), `test_player_reads` (in-use count), `tests/test_deathlink_hooks.py` (source shape of both detours, live-state clears, strides / flag offsets present in the research's functions, `kUnitDiePattern` unique at 0x354f70 / 0x399750).

## Decisions beyond the design
- Co-op send hold uses the players array (in-use elements != 1) since no gen3 co-op byte is anchored; R-G3-9 still has to confirm a real two-player game has two elements.
- ODST `level_advance` (the real mission end) clears live in the hook, not only `game_won`.
- `observe_logging=0` still removes the H3 hooks unless a seed locks them (existing rule), ODST / Reach hooks too: DeathLink in those games needs observe logging on (default).

## Not verified (user playtest)
R-x-1..4, R-G3-1/3/4/5/6/8/9: nothing here ran the game. The first real gen3 `HS:` post (R-G3-3) is the make-or-break check of the receive design; the DLL prints `[gen3post] ... post channel <verdict>` and `[deathlink] player_die game=... flags=... players=...` for it.
