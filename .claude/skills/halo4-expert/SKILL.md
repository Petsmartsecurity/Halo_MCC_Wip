---
name: halo4-expert
description: Halo 4 (MCC) engine and data expert for the halo-ap killsanity fork. Use for anything about halo4/halo4.dll, its cache files in halo4/maps, its AI placement data (squads, spawn points), runtime AI tables, kill-detection hooks, and porting Halo CE killsanity techniques to Halo 4. Not yet supported by the MCC-AP mod itself.
---

# Halo 4 expert

Status: **not started**. The mod supports only Halo CE today. Nothing below is verified unless marked.

## Verified (2026-11-21, read-only survey of the install)
- Module: `<MCC>/halo4/halo4.dll`; maps in `<MCC>/halo4/maps` (header magic `daeh`, u32 at +4 = 13; meaning per game unverified).
- Campaign maps present: m05_prologue, m10_crash, m020, m30_cryptum, m40_invasion, m60_rescue, m70_liftoff, m80_delta, m90_sacrifice, m95_epilogue (ca_*/dlc*/ff* are multiplayer/Spartan Ops)
- Baseline hash in `data/build_fingerprint.json`.

## Hypotheses to test first (unverified)
- (unverified) Squads with cells and spawn points; Prometheans (watchers resurrect knights) complicate 'killed' semantics.
- (unverified) Spartan Ops (spops) maps reuse the campaign AI system.
- No hook pattern from halo1.dll transfers; each must be re-found in this module and pass check_mod_patterns.

## How to start (when the plan reaches this game)
1. Read `../halo1-expert/SKILL.md` + LESSONS (the CE approach and its pitfalls).
2. Write a read-only cache reader for this game in `tools/halo4/`, golden-test it, register it.
3. Enumerate hostile AI per mission into `data/halo4/actors.json`; decide the stable identity unit.
4. Only then look for runtime kill hooks.

## Peers
`../halo-ap-orchestrator/ROSTER.md`. Lessons in `LESSONS.md`.
