# ADR-004: Halo 2 base support in our fork

Status: accepted for who-builds-it (user, 2026-11-22: "We build it", QUESTIONS #10). The scope defaults below are ours
and stay open to change until the first Halo 2 seed is released (QUESTIONS #13).

## Context
Upstream has no Halo 2 support; its roadmap (1.3.0 "refactor to support multiple games", then "Expansions: Halo 2")
means it may build its own. Nothing is shared upstream before Phase 7 (QUESTIONS #1), so a later merge is our cost.
Keep changes shaped so they could be offered: per-game tables, few edits to CE code paths, upstream's reserved ID scheme.

## Decisions
1. **Mission = one MCC menu entry**, numbered 1..15 in MCC order. Source: MCC's own `data/BuiltInData/Halo2.json`
   (LegacyMapName <-> `_map_id_halo2_*`). Note the order is not alphabetical: 07a Gravemind, 08a Uprising, 07b High
   Charity, 08b The Great Journey. IDs use upstream's scheme: `B = 200000 + 1000*n`; `B` = Access item and
   Complete location, `B+10+k` = chapter k. Max 215xxx, no collision with CE (1xxxxx) or kill IDs (1.02e9 range).
   A mission's number never changes; chapter numbers are append-only.
2. **The Heretic (n=1, map 00a) is a cutscene**: always allowed, no Access item, no checks. n=1 stays reserved. The
   other 14 missions are in the pool. (The Armory has no enemies to kill but is a normal mission.)
3. **Final mission per game.** Same rule as CE: a game's final mission opens once every other mission of that game in
   the pool is completed. Options `h2_enabled` (default off), `h2_final_mission` (default The Great Journey, or
   random). With several games on, the goal is every enabled game's final mission. CE-only seeds must come out
   the same as today (same items, locations, slot_data values): regression-tested.
4. **First release scope:** mission access, mission complete, chapters. Not in scope: Halo 2 skulls and terminals
   (no `OnSkullClaimed` in halo2.dll), mission-select UI locking (8.H2.8). Until 8.H2.8 a locked mission is refused
   the way CE's fallback does it: it loads, then is sent back to the menu.
5. **The first Halo 2 build that runs in the game only observes.** It logs mission load, complete, chapter and kill
   events and changes nothing (no quit, no lock, no checks for Halo 2). Locking and checks are turned on only after one
   user session confirms the events. This also answers QUESTIONS #12: telemetry comes with that build, not as a
   separate one.
6. **One DLL, per-game hook sets.** CE hooks are not edited beyond what a shared monitor loop needs. H2 hooks live in their
   own files, scan only halo2.dll (so `check_mod_patterns` can attribute them) and resolve globals from RIP-relative
   operands. A missing signature turns off that hook only and says so in the DLL console; it never blocks CE.
7. **Pipe messages carry the game** by mission code: H2 codes (`03a_oldmombasa`) never collide with CE codes (`a10`), so
   the launcher picks the table from the code in MISSION_LOAD / MISSION_COMPLETE; no protocol version change.

## Amendment 2026-11-24 (PLAN 8.H2.9b, QA 8.H2.9 m5): ID blocks
- Halo 2 hidden-skull locations are `B + 21` (and `B + 22` for the second skull of Outskirts), B = 200000 + 1000n; chapters keep `B+11..B+19`.
- Halo 2 skull items are `92000 + MCC skull bit` (92000..92037), named `<Skull> Skull (Halo 2)`; Halo CE's legacy disablers stay `90001..90023`.
  The block `9g000..9g999` (g = 2 for Halo 2, 3 for Halo 3, ...) is reserved for game g's skull items; later games take their block, nobody improvises.
- The table is frozen in `tools/h2/build_skulls.py` and pinned by a literal id -> name table in `tests/test_h2_skulls.py` and the apworld test (released IDs only grow).

## Consequences
- Launcher and DLL 10-entry arrays (`COMPLETION_LOCATIONS`, `COMPLETED:`, `ItemHandler`) become keyed by location ID.
- `PendingChecks`' single goal flag becomes one flag per game; GOAL is sent when all enabled games have theirs.
- If upstream ships Halo 2 with different IDs, our seeds stay ours; reconciling is a Phase 7 decision.
