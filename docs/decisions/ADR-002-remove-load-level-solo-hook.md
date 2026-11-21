# ADR-002: Remove the `load_level_solo` hook; make `mission_complete` unique

Status: accepted (2026-11-21, PLAN 2.3).

## Context
- `hooks/load_level_solo.cpp` hooked the first match of a 19-byte prologue in halo1.dll. That prologue matches
  **81** functions. A headless Ghidra dump (`tools/shared/ghidra_sig.ps1`) shows they're one generated
  template (Scaleform binding thunks, 0x200 apart) that differ only in RIP-relative global addresses. Those
  bytes must be wildcarded to survive game updates, so **no update-proof byte signature can pick out
  LoadLevelSolo**. Identifying it would need the Scaleform name-to-function table, which is Phase 3-scale work.
- The hook was diagnostic only. It sent `LOAD_LEVEL_SOLO fired`, which the launcher never handled. Mission
  identity comes from `mission_load`/`mission_complete`, so nothing used the hook.
- Its detour read up to 8 arbitrary pointer-sized values from the game's arguments with no `__try` guard: a
  crash risk inside MCC for zero benefit.
- `mission_complete`'s 31-byte prologue matched twice (0xac3854 intended, 0xd57cb0). It was right only because
  the first match wins.

## Decision
1. Delete `hooks/load_level_solo.{cpp,h}`, their vcxproj entries and the install/uninstall calls in `dllmain.cpp`.
2. Extend `kGameWonPattern` through the stack-cookie load (`48 8B 05 ? ? ? ? 48 33 C4 48`): it is unique.
   Unique at 34 tokens; we use 42 for margin.
3. `KNOWN_AMBIGUOUS` in the pattern gate is now empty: any ambiguous signature fails the gate.

## Consequences
- One fewer hook, and the pipe protocol loses an unused message. If LoadLevelSolo is ever needed (e.g. to read
  the chosen difficulty), find it through the Scaleform binding table and give it its own ADR.
- Upstream PR candidate (needs the user's OK).
