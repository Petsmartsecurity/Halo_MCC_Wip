# Playtest 2026-12-03: Halo 3 locking (8.H3.B3, Part 1 of PLAYTEST-next-session)

Sources: DLL console (pasted by the user), `dist/HaloAP-release/haloap_telemetry_20261203-232449.jsonl` (383 lines),
AP server log (seed-h3, port 38282, slot H3Test, client 1.2.11). Parts 2-4 (ODST observe, Reach observe, DeathLink) were
not played: only menu navigation into ODST and Reach. DeathLink room (38283) saw no connection.

## Result: PASS

| Check | Evidence | Result |
|---|---|---|
| Locked Crows Nest refused from the menu | `change map=3020 path=020_base lock=null why=locked` (t=111109), console `[h3] blocked: mission 3 (locked)` | PASS |
| Unlocked Sierra 117 / The Storm load | `lock=allow why=unlocked` for 010_jungle (x3) and 040_voi | PASS |
| Sierra 117 chapter checks | titles idx 0,1,2 -> server: Walk It Off, Charlie Foxtrot, Quid Pro Quo | PASS |
| Sierra 117 completion | `ev=won first=1 sent=1`, `mission_end reason=won`, server: Sierra 117 Complete, `Halo 3 completions updated: 1` | PASS |
| D9 after the win: back to the menu | the queued auto-advance to 020_base was nulled (`why=locked`, t=1256057) -> MCC menu | PASS (locked next mission; the unlocked-next case is untested) |
| Revert does not count as a completion | 2 reverts in the Sierra 117 run, one `won` | PASS |
| The Storm chapter | title idx 0 -> server: The Storm - Ghost Town | PASS |
| Quit to menu: no check | quit paths `mode=3 quit=1 path=mainmenu`, no `won` | PASS |
| MCC menu -> CE -> Halo 3 round trip, no `ALREADY_CREATED` | CE hooks: `replaced a stale MinHook entry of the same halo1.dll build: ok` (x6 reloads); H3 `re-attaching` each time | PASS |
| CE list filter still works | CE menu: missions 0-9 all skipped (this H3-only seed owns no CE access), `20 allocs` | PASS |

## Findings
1. **Menu labels (exact):** `HALO 3`, `HALO 3 ODST` (no colon; the comment in `mission_select_logic.h` says "HALO 3: ODST"),
   `HALO: REACH`, `HALO: CE ANNIVERSARY`. The game gate matches all of them (tokens HALO 3 / ODST / REACH). Fix the comment.
2. **For 8.UI (hide locked missions):** every non-CE campaign list logs `Chapter tab setup complete, 0 allocs`: the CE
   allocator hook sees NO row allocations for Halo 3, ODST or Reach. Those lists are built by another path, so 8.UI's
   research must find each game's row builder; the CE widget path does not carry over as-is.
3. **Cosmetic:** `[items] Unknown item recieved: 1` = the apworld's plain `filler` item (id 1). Treat id 1 as a known no-op
   (and fix the "recieved" typo).
4. `[deathlink] caps: send=0 recv=0 why=no_player_natives` before halo1.dll loads, `send=1 recv=1 why=ok` after: expected.

## Still to play
Part 2 ODST observe, Part 3 Reach observe (Reach row count, a mission to the end), Part 4 DeathLink. The D9 case where
the next mission is unlocked (auto-advance must still go to the menu) is untested.
