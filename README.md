# halo-ap

Adds kill checks ("killsanity") to [MCC-AP](https://github.com/spencer2585/MCC-AP), the Archipelago randomizer for
Halo: The Master Chief Collection. Halo CE first, then the other MCC games.

**Supported games:** Halo CE, Halo 2, Halo 3, Halo 3: ODST, and Halo: Reach (DeathLink and observe only so far). "Every game" /
"all supported games" anywhere in this repo means that list: **Halo 4 is not supported** (no apworld, launcher or DLL side).

- Plan: `docs/PLAN.md` · Decisions: `docs/decisions/` · Lessons: `docs/LESSONS-shared.md`
- Experts (Claude skills): `.claude/skills/` (orchestrator, archipelago, mcc-ap, halo1..halo4)
- Gates: `powershell -File tools/run-gates.ps1`

Halo CE data so far (from the installed map files, Normal difficulty): 394 hostile encounters, 1,626 hostile
squads, ~5,100 placed enemies. A squad picks its spawn spots at random, so a single enemy has no stable identity.
Checks are keyed on encounter/squad, or on kill-count milestones (ADR-001).
