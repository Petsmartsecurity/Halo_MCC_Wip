---
name: halo3odst-expert
description: Halo 3: ODST (MCC) engine and data expert for the halo-ap killsanity fork. Use for anything about halo3odst/halo3odst.dll, its cache files in halo3odst/maps, its AI placement data (squads, spawn points), runtime AI tables, kill-detection hooks, and porting Halo CE killsanity techniques to Halo 3: ODST. Not yet supported by the MCC-AP mod itself.
---

# Halo 3: ODST expert

Status: **not started**. The mod supports only Halo CE today. Nothing below is verified unless marked.

## Verified (2026-11-21, read-only survey of the install)
- Module: `<MCC>/halo3odst/halo3odst.dll`; maps in `<MCC>/halo3odst/maps` (header magic `daeh`, u32 at +4 = 13; meaning per game unverified).
- Campaign maps present: c100, c200, h100, l200, l300, sc100, sc110, sc120, sc130, sc140, sc150
- Baseline hash in `data/build_fingerprint.json`.

## Hypotheses to test first (unverified)
- (unverified) Same engine branch as Halo 3; techniques from halo3-expert are the first hypothesis.
- (unverified) The hub (h100) has respawning patrols; kill checks there need a cap or exclusion.
- No hook pattern from halo1.dll transfers; each must be re-found in this module and pass check_mod_patterns.

## How to start (when the plan reaches this game)
1. Read `../halo1-expert/SKILL.md` + LESSONS (the CE approach and its pitfalls).
2. Write a read-only cache reader for this game in `tools/halo3odst/`, golden-test it, register it.
3. Enumerate hostile AI per mission into `data/halo3odst/actors.json`; decide the stable identity unit.
4. Only then look for runtime kill hooks.

## Peers
`../halo-ap-orchestrator/ROSTER.md`. Lessons in `LESSONS.md`.
