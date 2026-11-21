---
name: halo1-expert
description: Halo: Combat Evolved (MCC) engine and data expert for the halo-ap killsanity fork. Use for anything about halo1.dll, Halo CE cache files (halo1/maps/*.map), tag layouts (scenario, encounters, squads, actor variants, bipeds), AI placement and difficulty counts, runtime actor/encounter tables, CE kill detection hooks, and turning CE enemies into stable Archipelago check IDs.
---

# Halo CE expert

Game files: `<MCC>/halo1/halo1.dll`, `<MCC>/halo1/maps/{a10,a30,a50,b30,b40,c10,c20,c40,d20,d40}.map`.
Baseline build: `2025.08.16.178512.1-Release` (`data/build_fingerprint.json`). Re-verify everything on change.

## Verified (2026-11-21, by `tools/h1/*` against the installed maps)
- Cache header magic `daeh`, version 13, uncompressed. Tag data offset at header+0x10. Tag array pointer at
  tag-data+0; memory base = tag_array_ptr - 0x28 (=0x50000000 on a10). Tag entry 32 bytes:
  class fourcc (reversed), +12 id, +16 name ptr, +20 data ptr.
- Struct layouts come from Invader's definitions (`tools/h1/defs/`, SnowyMouse/invader 20a2301). `tagdef.py`
  recomputes all 361 struct sizes and they match Invader's declared sizes (unit test).
- Scenario: actor palette @0x420, encounters @0x42C. Encounter 176 B, squad 232 B, starting location 28 B.
- Encounter `team index` is almost always "default by unit": hostility = actor_variant.unit -> biped
  `default team` (Unit+384). Teams seen: covenant, flood, sentinel (hostile); human and unused6 (`marine_suicidal`, c10) are treated as
  non-hostile. A squad's actors = per-location overrides plus the squad actor (910 squads have no squad actor).
- **A squad spawns `normal diff count`/`insane diff count` actors (interpolated by difficulty) chosen from its
  starting locations, which usually outnumber the count.** So an individual enemy has no stable identity in data;
  the stable unit is (mission, encounter index, squad index). Per-enemy checks would need "Nth kill in squad".
- Totals (hostile, count>0 on any difficulty, incl. location overrides): 394 encounters, 1,626 squads, 5,115
  enemies on Normal. Catalog (monitor excluded): 388 encounters, 1,591 squads, 25 of them spawn nothing on Normal. Full dump:
  `data/h1/actors.json` (regenerate: `python -I tools/h1/enum_actors.py <maps> data/h1/actors.json`).

## Runtime (verified in Ghidra 2026-11-21; details + RVAs in docs/research/h1-kill-path.md)
- HaloScript function table in .rdata: `[ret type][name*][parser][evaluate]`; find any script function by its name pointer.
- AI index = encounter | sub<<16 | kind<<30 (0 enc, 1 platoon, 2 squad).
- Runtime arrays: encounters 0x58 B (living +0x28, first squad +4), squads **0x20 B** (living +0x18, total +0x16),
  platoons 0x0C B, actors 0x66C B (encounter handle +0x28 & 0xFFFF, **squad +0x2E**, platoon +0x30, variant +0x4C). The scenario's +0x42C encounter count matches the Invader offset.
- Kill event = actor_died (0xc040cc), reached from the unit death handler (0xb04564). **Erases also call actor_died**
  via actor_erase (0xc03ea8), so guard with a flag (ADR-003).
- Ghidra project: `re-projects/halo1` (rebuild: tools/shared/ghidra_analyze.ps1, ~11 min). Query: ghidra_query.ps1.

## Unverified — must be proven before use
- (partly verified) Every real death reaches actor_died exactly once: needs in-game telemetry (PLAN 4).
- (unverified) Placed != spawned: encounters can be script-only (`ai_place`), route-dependent, or respawning.
  Reachability must come from playthrough telemetry, not from map data alone.
- (unverified) Vehicle-mounted enemies (ghost/banshee/wraith drivers) die as actors the same way.

## Reuse
Shared: `tools/shared/sigscan.py` (offline patterns), `check_mod_patterns.py`, `build_fingerprint.py`.
CE-only: `tools/h1/maplib.py` (read-only cache reader), `tagdef.py` (Invader layout calc), `enum_actors.py`.
`tagdef.py` + Invader defs are CE-only (H2+ have different tag systems); `maplib` pattern of "read-only,
fingerprinted, golden-tested" is the template for the other games.

## Peers
`../halo-ap-orchestrator/ROSTER.md`. Lessons in `LESSONS.md`.
