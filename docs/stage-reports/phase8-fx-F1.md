# Phase 8.FX F1: cross-game effects framework

Status: done, full gate all PASS (`SKIP_REQUIREMENTS_UPDATE=1 powershell -File tools/run-gates.ps1`). Nothing committed.

## What changed
- `effect_table.h`: `EffectDef` split into `SlotDef {id,name,trap,durationMs,group}` + `CellDef {id,game,apply,undo}`, `enum class Game {None,Ce,H2}`,
  `FindSlot`, `FindCell(id, game)`. 15 slots, 15 CE cells (same text as before), no H2 cells.
- `effect_queue.h`: `Gate` gets `game` (default None) and `coopHold` (default false; holds everything incl. expiry). `Tick` picks the cell of
  `g.game`; no cell = held. `Add` merges a new index into a pending slot (`Enqueue::Merged`): one-shots collapse, timed add duration capped at
  3x base; merged index goes into `m_applied` (re-send = AlreadyApplied = re-ack). `Action.durationMs` carries the merged duration through
  `Failed()`. Reassert/cleanup undo is remembered per state group (replaces the table scan `GroupUndo`).
- `effects.cpp`: sets `gate.game = Ce`; acks `Merged` like an applied item; `FindSlot` for the trap flag.
- Launcher: verified no change needed (`EffectCursor::OnDone(id,index)` just clears the in-flight entry; the merged ack uses the same EFFECT_APPLIED message).
- `check_effect_commands.py`: `parse_slots/parse_cells/parse_table` (joined rows with `game`); `check()` only checks CE cells.
- `items.py`: `EFFECT_SUPPORT` mirror, `effect_pool(world)`, `effects_enabled` = option AND pool non-empty; filler draw uses the pool (same RNG
  consumption for CE-only).

## Tests added
- `test_effects.cpp`: table sanity rewritten for slots/cells; merge (one-shot, timed + 3x cap, re-send, failed keeps merged duration);
  dispatch by game (H2/None held, then applied in CE); coopHold (incl. expiry held). Old 64-limit check replaced (see below).
- `test_effect_ids_agree.py`: EFFECT_SUPPORT == DLL cells; row/cell parse counts; other games' cells ignored by the checker.
- `apworld test_effects.py` `TestCompletenessRule`: CE-only pool == table, H2 or CE+H2 -> empty/off, shared-slot filtering, one-kind pool filler draw.
- `ce_golden` untouched and passing.

## Gate
unit-tests, build-fingerprint, hook-symbols, hardcoded-offsets, effect-commands (15 cells, 9 native, 0 problems), effect-natives, h1-catalog,
generated, release-package, mod-build, native-tests, apworld-tests: all PASS.

## Unsure / for the orchestrator
- With 15 slots and merging, the queue can never hold more than 15 items, so `kQueueMax`/`Enqueue::Full` is now unreachable (kept as a guard; the test of it was replaced).
- Behaviour change by the ADR rule: a CE+H2 seed (or H2-only) now generates NO effect items until F3 adds H2 cells (before: CE+H2 had them).
- `Gate.game` defaults to None, so any caller that forgets to set it holds everything (safe default); test helpers set Ce.
- Merging only applies to a slot that is pending; a slot whose apply is in flight (native op) does not absorb new indexes.

## QA fixes (phase8-fx-F1-qa.md)
- M1: cleanup/reassert/undo commands carry their game (`Action.game`, `m_cleanup` of (game, command), `m_state` keyed (game, group)); posted
  only while that game is live, otherwise held until it is. Native test: Moon Gravity in CE, mission change, H2/None post nothing, CE posts the reset.
- m1: `Failed()` folds an apply into a same-slot pending entry (one entry; failed index stays accounted; `TakeFoldedAcks()` drained in
  `EffectsTick` and acked). Test: one Grenade Pack, not two.
- m2: `get_filler_item_name` returns "filler" when the chosen kind is empty (RNG draws unchanged); test covers pct 0/100 with traps-only and good-only pools.
- m3: ADR-006 decision 5 documents that merged indexes are acked at merge and lost if the primary is later skipped (behaviour unchanged).
- m4/m5: trap-merge test added; stale comments fixed (effect_queue.h, effect_cursor.h). kQueueMax/Full kept as an untested guard.
- Full gate: all PASS.
