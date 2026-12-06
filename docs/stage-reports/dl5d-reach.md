# DL5d: DeathLink in Halo: Reach, and the end of DL5 (2026-12-06)

Design: ADR-008 DL5 addendum, `docs/research/deathlink-all-games.md` section 5, QUESTIONS #32 (c). Gate `run-gates.ps1 -Fast`: see the last section.

## Built
- **Hook `unit_die` 0x489aac** (hook #11 of 16; the existing `kUnitDiePattern` moved into the hook table, `P_UNIT_DIE` after `P_SEGMENT`, `check_hooks.py` SPECS reordered). Pre-hook, all five argument registers and the result pass through, original once. `check_hook_callers.py`: 0 FAIL / 0 WARN (61 hooked targets; Reach's unit_die has 2 direct sites).
- **Reads:** players array `tls[0x18]` (data +0x50, bitmap +0x58, count +0x44, 64-bit element size at +0x20, stride 0x490, unit +0x28); object flag word via `tls[0x10] -> +0x50` entries, +0x138 (`unit_kill` 0x20, silent 0x60 also carries 0x20) normalised to `ekf & 0x20`. Co-op = more than one player element in use (send held), `game_is_cooperative` holds the receive in-line.
- **Live state:** a start Load whose run gate (campaign map id, game type, mode) is true makes it live; Reset keeps it; every `change_immediate`, the first `game_won` evaluate (any run end, Lone Wolf's scripted end included), shell 0x2 / 0xD and attach / detach clear it; no Load-less revive after a win. Attach-late marks it live.
- **Lone Wolf (#32 c):** normal deaths send. Its scripted end is a `unit_kill` (flag 0x20: never sent) and the won / credits transition clears live, so nothing after it is sent. The DLL logs every player death's raw flag word (`[deathlink] player_die ... flags=`) for R-G3-7. The credits map and the Noble Actual cutscene map have no player combat; no extra rule.
- **Receive:** `HasReceivePath` is now true for every game (`g != None`); the kill goes through `Gen3PostHaloScript` (Reach's pump skips a post without a valid scenario handle with a console message, so a menu post is harmless). `DEATHLINK_CAPS game=reach`.
- **apworld:** Reach has no `reach_enabled` option in the world yet (`games.py` lists CE, H2, H3, ODST), so the 1.2.13 requirement rule cannot include it: NOT done. Add `"R"`/reach to `GAMES` and the rule picks it up (`any(... code != "CE")`) when the Reach world step lands; a test for it belongs there.
- **Texts:** `mcc_options.py` comment, `docs/FRIENDS-SETUP.md` (header, section 6b), `docs/PLAYTEST.md` new section "DeathLink, every game (DL5)" (per game: caps, send, nothing-sent sweep, receive incl. the first gen3 post, dropped / held cases, burst, co-op; cross-game amnesty 2/3 across Halo 2 then CE; queued kill then game switch; ODST hub / flashback; Reach Lone Wolf end; Halo 2 Arbiter; Halo 3 vehicle).
- Tests: `test_deathlink_logic` (every game posts, every game has a path), `tests/test_deathlink_hooks.py` (Reach detour shape and live clears, stride / flag offsets, pattern unique at 0x489aac), `tools/shared/check_hooks.py` table.

## Not done / open
- Reach apworld enable option and the 1.2.13 rule for it (see above).
- All runtime checks (R-x-1..4, R-H2-*, R-G3-*) need the user's playtest; `observe_logging=0` removes the H2 / H3 / ODST / Reach hooks (existing rule), so DeathLink in those games needs it on (default).
- Opus QA of DL5b-d not run.
