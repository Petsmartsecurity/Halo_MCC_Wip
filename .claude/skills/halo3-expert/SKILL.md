---
name: halo3-expert
description: Halo 3 (MCC) engine and data expert for the halo-ap killsanity fork. Use for anything about halo3/halo3.dll, its cache files in halo3/maps, its AI placement data (squads, spawn points), runtime AI tables, kill-detection hooks, and porting Halo CE killsanity techniques to Halo 3. Not yet supported by the MCC-AP mod itself.
---

# Halo 3 expert

Status: **not started**. The mod supports only Halo CE today. Nothing below is verified unless marked.

## Verified (2026-11-21, read-only survey of the install)
- Module: `<MCC>/halo3/halo3.dll`; maps in `<MCC>/halo3/maps` (header magic `daeh`, u32 at +4 = 13; meaning per game unverified).
- Campaign maps present: 005_intro, 010_jungle, 020_base, 030_outskirts, 040_voi, 050_floodvoi, 070_waste, 100_citadel, 110_hc, 120_halo, 130_epilogue
- Baseline hash in `data/build_fingerprint.json`.

## Hypotheses to test first (unverified)
- (unverified) Squads with per-difficulty spawn counts and squad groups; shared.map/campaign.map hold common tags.
- (unverified) Scripts place many squads dynamically (ai_place); reachability needs telemetry.
- No hook pattern from halo1.dll transfers; each must be re-found in this module and pass check_mod_patterns.

## How to start (when the plan reaches this game)
1. Read `../halo1-expert/SKILL.md` + LESSONS (the CE approach and its pitfalls).
2. Write a read-only cache reader for this game in `tools/halo3/`, golden-test it, register it.
3. Enumerate hostile AI per mission into `data/halo3/actors.json`; decide the stable identity unit.
4. Only then look for runtime kill hooks.

## Peers
`../halo-ap-orchestrator/ROSTER.md`. Lessons in `LESSONS.md`.
