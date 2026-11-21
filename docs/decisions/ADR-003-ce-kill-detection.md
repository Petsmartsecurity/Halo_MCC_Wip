# ADR-003: How the DLL detects Halo CE kills

Status: proposed (2026-11-21; corrected after Phase 3 QA: squad/platoon swap, handle mask, depth counter). Accepted once Phase 4 telemetry confirms the R items in `docs/research/h1-kill-path.md`.

## Options considered
1. **Poll the squad/encounter living counts every tick** (pure reads, no detour). Simple and can't break game
   logic, but a falling count can't tell a kill from an erase, a migration or a cleanup.
2. **Hook the death path at `actor_died` (0xc040cc)**: an exact event per actor, with the encounter, squad and
   variant at hand. Erases also pass through it (via actor_erase 0xc03ea8), so that has to be filtered out.
3. Hook damage/unit code (0xb04564 or lower): more data (damage owner), but bigger functions and more coupling.

## Decision
Option 2, with a guard:
- Detour **actor_erase (0xc03ea8)**: increment a thread-local erase depth counter (not a bool: QA), call the original,
  then decrement it.
- Detour **actor_died (0xc040cc)**: before calling the original, read the actor's encounter (`+0x28 & 0xFFFF`), squad
  (+0x2E), platoon (+0x30), variant (+0x4C), flags (+6) and unit handle (+0x10) under `__try/__except`. Report it as a
  kill only when the erase depth is 0, otherwise as an erase. Then call the original.
  Do no work beyond reads and a queue push inside the game thread.
- The DLL sends raw `KILL`/`ERASE` events over the pipe; the **launcher** maps them to catalog IDs. That keeps code
  injected into MCC to reads and a queue push, and the catalog lives in one place. Squad wipes are judged
  **after** the original returns (the recount has then run): squad record (0x20 array) living (+0x18) == 0 and total
  (+0x16) > 0.
- Option 1's reads are kept as a cross-check in telemetry mode only.

## Amendment (2026-11-21, QUESTIONS #9)
The user chose to count `ERASE` events in hostile catalog squads as kills. The DLL is unchanged (it still labels the
two kinds); the launcher's KillTracker and `reachability.py` treat both as a kill, de-duplicated by actor handle. A
scripted `unit_kill` death (unit kill flag 0x20) still does not count. Telemetry run 1 saw 9 hostile erases in a10
and none in b40, so the effect on milestones is small.

## Consequences
- Two new hooks, both with unique signatures whose bytes pin the actor size (fail closed on layout change).
- Actor/encounter/squad table addresses are resolved from the matched functions' RIP-relative operands at runtime,
  not hard-coded (mcc-ap-expert rule 1).
- Script `ai_kill` victims never reach actor_died (the actor is detached first), so they don't count. That matches
  QUESTIONS #5's default. Flood infection forms (swarms) die through 0xc044c8 and are excluded unless telemetry shows
  they matter.
