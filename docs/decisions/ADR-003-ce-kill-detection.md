# ADR-003: How the DLL detects Halo CE kills

Status: proposed (2026-11-21). Accepted once Phase 4 telemetry confirms the R items in `docs/research/h1-kill-path.md`.

## Options considered
1. **Poll the squad/encounter living counts every tick** (pure reads, no detour). Simple and can't break game
   logic, but a falling count can't tell a kill from an erase, a migration or a cleanup.
2. **Hook the death path at `actor_died` (0xc040cc)**: an exact event per actor, with the encounter, squad and
   variant at hand. Erases also pass through it (via actor_erase 0xc03ea8), so that has to be filtered out.
3. Hook damage/unit code (0xb04564 or lower): more data (damage owner), but bigger functions and more coupling.

## Decision
Option 2, with a guard:
- Detour **actor_erase (0xc03ea8)**: set a thread-local `g_inErase = true`, call the original, clear it.
- Detour **actor_died (0xc040cc)**: before calling the original, if `!g_inErase`, read the actor's encounter
  (+0x28), squad (+0x30) and variant tag (+0x4C) under `__try/__except`, and queue an event. Then call the original.
  Do no work beyond reads and a queue push inside the game thread.
- A worker on the DLL side maps events to catalog IDs and emits `LOCATION_CHECKED: <id>`. Squad wipes are judged
  **after** the original returns (the recount has then run): squad living (+4) == 0 and spawned (+2) > 0.
- Option 1's reads are kept as a cross-check in telemetry mode only.

## Consequences
- Two new hooks, both with unique signatures whose bytes pin the actor size (fail closed on layout change).
- Actor/encounter/squad table addresses are resolved from the matched functions' RIP-relative operands at runtime,
  not hard-coded (mcc-ap-expert rule 1).
- Script kills (`ai_kill`) still count unless filtered (QUESTIONS #5); Flood swarm accounting is open.
