---
name: haloreach-expert
description: Halo: Reach (MCC) engine and data expert for the halo-ap killsanity fork. Use for anything about haloreach/haloreach.dll, its cache files in haloreach/maps, its AI placement data (squads, spawn points), runtime AI tables, kill-detection hooks, and porting Halo CE killsanity techniques to Halo: Reach. Not yet supported by the MCC-AP mod itself.
---

# Halo: Reach expert

Status: **not started**. The mod supports only Halo CE today. Nothing below is verified unless marked.

## Verified (2026-11-21, read-only survey of the install)
- Module: `<MCC>/haloreach/haloreach.dll`; maps in `<MCC>/haloreach/maps` (header magic `daeh`, u32 at +4 = 13; meaning per game unverified).
- Campaign maps present: m05, m10, m20, m30, m35, m45, m50, m52, m60, m70, m70_a, m70_bonus (20_/30_/45_/50_/70_ and ff*/cex_* are multiplayer/firefight)
- Baseline hash in `data/build_fingerprint.json`.

## Hypotheses to test first (unverified)
- (unverified) Reach squads use cells / squad templates with randomized character choice; identity may need to be squad + cell.
- (unverified) Firefight maps (ff*) share the AI system and could reuse kill hooks later.
- No hook pattern from halo1.dll transfers; each must be re-found in this module and pass check_hooks.

## How to start (when the plan reaches this game)
1. Read `../halo1-expert/SKILL.md` + LESSONS (the CE approach and its pitfalls).
2. Write a read-only cache reader for this game in `tools/haloreach/`, golden-test it, register it.
3. Enumerate hostile AI per mission into `data/haloreach/actors.json`; decide the stable identity unit.
4. Only then look for runtime kill hooks.

## Peers
`../halo-ap-orchestrator/ROSTER.md`. Lessons in `LESSONS.md`.

- (8.REACH.1) Reader exists: `tools/reach/maplib.py` `ReachMap` (shared `tools/shared/gen3_maplib.py`, header 0xA000, ptr magic 0x50000000); `tests/test_reach_maplib.py` covers all 12 maps. Script walk/locale helpers: `tools/shared/scnr_script_walk.py` (utf-8 locale option, `follow_types=(8, 10)`). Enumeration is 8.REACH.2.
