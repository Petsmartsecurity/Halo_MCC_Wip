# QA 8.FX F1 (cross-game effects framework) - T2 review

Verdict: **GO-with-fixes** (0 Blocker, 1 Major, 5 Minor). Nothing is wrong for CE play today; M1 must be fixed before F3 wires a second game.

Checked: old 15 rows vs new slot+CE cell join compared field by field by script: identical. `python -I -m unittest discover -s tests`
191 OK; `run-ap-tests.ps1` 211 OK (1 skip, ce_golden included); `build-native-tests.ps1` all OK. Scratch probe (scratchpad, not in repo)
compiled against effect_queue.h to confirm m1 and M1 below.

Ack/merge: sound. Merged index goes into m_applied + acked (effects.cpp:55-58); a re-send is AlreadyApplied -> re-ack, never re-queued;
the launcher's in-flight map is per index (effect_cursor.cpp:68-74), so out-of-order acks are fine. Crash/new process: the unacked
primary is re-sent and applied once; merged indexes are gone by design (ADR-006 5). Traps: primary still acked before post. HaloScript
applies leave m_pending and post under the same lock, so nothing can merge into a mid-post item; Failed() keeps the merged duration.
Dispatch: no cell -> `continue` (held, order kept); Game::None never matches a cell. effects.cpp sets Ce, so CE mission-change,
deferred undo and M1 reassert are unchanged (st.undo == old GroupUndo for gravity/speed). EFFECT_SUPPORT == DLL cells is an exact dict
equality (strong); enabled_games() returns "CE"/"H2" == support keys. CE-only pool/order/weights/RNG unchanged. A CE+H2 seed now draws
plain "filler" (effects_enabled False, slot_data effect_items 0): no other breakage, excluded locations still get filler.

## Major
**M1 - Deferred undo / re-assert commands are game-blind, so they can be posted into a different game's mission.**
`VoidTimers()` (effect_queue.h:202-207) puts the stored undo strings (`a.undo`, `st.undo`, taken from the cell of the game that applied it,
:168, :172) into one `m_cleanup` set, and every state group with `everTouched` is re-added at EVERY later mission change. `Tick` emits
these as Cleanup (:148-151) and Reassert (:152-156) with no `FindCell(..., g.game)` check, and before the dispatch filter; Undo at
expiry is safe only because timers are voided on leaving a mission. Probe: Moon Gravity applied in CE, mission load, Tick with
`game = H2` -> `Cleanup (physics_constants_reset)` returned. Also posts with `game = None` while inMission. Latent in F1 (gate.game is
always Ce), but ADR-006 3 says an effect "never applies in the wrong game" and this is the framework step. Fix: tag cleanup entries and
state groups with their game (e.g. `std::set<std::pair<Game,std::string>>`, `m_state` keyed by (game, group)) and emit only those of
`g.game` (a CE engine's gravity does not leak into H2, so the CE cleanup waits for the next CE mission); add a native test for it.

## Minor
- m1: an index arriving while its slot's native op is in flight is Queued (the item left m_pending at Tick); on Deferred `Failed()` push_fronts the old one (effect_queue.h:123) -> two pending entries of one slot, both applied (probe: 2 Grenade Packs). Bounded at 2 per slot; the report's "never more than 15 queued" is wrong. Fix: in Failed(), fold into an existing pending entry of the same slot.
- m2: items.py:109 `pool = pool or traps or good`: with trap_percentage 0 and a traps-only pool it generates traps, against the option. Not reachable with today's or the planned F2/F3 support sets. Return "filler" when the chosen kind is empty (keeps the RNG draw count the same for CE).
- m3: merged indexes are acked EFFECT_APPLIED at merge time; if the primary later ends EFFECT_SKIPPED (Unsupported / 5 hard failures, effects.cpp:99-104), telemetry reports them applied though nothing ran. Accepted by ADR-006 5; log the merged count when skipping the primary.
- m4: tests do not cover trap merge (ack path), merge while a native is in flight/deferred (m1), cleanup/reassert with a non-CE or None game (M1), or trap_percentage 0 + traps-only pool (m2; only the 100%/good-only direction is tested).
- m5: stale comments: effect_queue.h:2 "Pure logic of the CE effect queue", effect_cursor.h:2/17 "CE effect items"; `kQueueMax`/Full kept but no longer tested.
