---
name: halo2-expert
description: Halo 2 (MCC) engine and data expert for the halo-ap killsanity fork. Use for anything about halo2/halo2.dll, its cache files in halo2/h2_maps_win64_dx11, its AI placement data (squads, spawn points), runtime AI tables, kill-detection hooks, and porting Halo CE killsanity techniques to Halo 2. Not yet supported by the MCC-AP mod itself.
---

# Halo 2 expert

Status: **not started**. The mod supports only Halo CE today. Nothing below is verified unless marked.

## Verified (2026-11-21, read-only survey of the install)
- Module: `<MCC>/halo2/halo2.dll`; maps in `<MCC>/halo2/h2_maps_win64_dx11` (header magic `daeh`, u32 at +4 = 13; meaning per game unverified).
- Campaign maps present: 00a_introduction, 01a_tutorial, 01b_spacestation, 03a_oldmombasa, 03b_newmombasa, 04a_gasgiant, 04b_floodlab, 05a_deltaapproach, 05b_deltatowers, 06a_sentinelwalls, 06b_floodzone, 07a_highcharity, 07b_forerunnership, 08a_deltacliffs, 08b_deltacontrol
- Baseline hash in `data/build_fingerprint.json`.

## Hypotheses to test first (unverified)
- (unverified) H2 replaced CE encounters with squads + starting locations + zones; the squad is likely the stable unit again.
- (unverified) Classic and Anniversary graphics share one simulation in halo2.dll; checks must not depend on the renderer.
- No hook pattern from halo1.dll transfers; each must be re-found in this module and pass check_mod_patterns.

## How to start (when the plan reaches this game)
1. Read `../halo1-expert/SKILL.md` + LESSONS (the CE approach and its pitfalls).
2. Write a read-only cache reader for this game in `tools/halo2/`, golden-test it, register it.
3. Enumerate hostile AI per mission into `data/halo2/actors.json`; decide the stable identity unit.
4. Only then look for runtime kill hooks.

## Peers
`../halo-ap-orchestrator/ROSTER.md`. Lessons in `LESSONS.md`.
