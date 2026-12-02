# 8.REACH.1 - lift shared tooling + Reach map reader (T1, tooling only)

Built
- `tools/shared/gen3_maplib.py`: the H3 reader as `Gen3Map(header_len=0x4000, ptr_magic=0)`, `cstr(encoding=)`; `tools/h3/maplib.py` is a 20-line wrapper (`H3Map`, `HEADER_LEN`).
- `tools/reach/maplib.py`: `ReachMap` (0xA000, +0x50000000), `CAMPAIGN` (12 maps); `tests/test_reach_maplib.py` (tags, scenario, 5 blocks, spawn points/designer cells, palette tag ref, stringids on all 12 maps; skips without MCC).
- `tools/shared/scnr_script_walk.py` (owner walk, English locale + utf-8 flag), `tools/shared/missions_common.py` (comments, campaign, display_name, to_json, --check tail), used by H2/H3/ODST `build_missions.py`.
- REGISTRY, halo3-/haloreach-expert notes updated. QUESTIONS #24: `actors_common` (scoping item (d)) not lifted, deferred to 8.REACH.2.

Byte-identical regeneration (read-only on the install; before = old tools, after = new, `cmp` of all six; also equal to committed `data/`)
| output | result |
|---|---|
| halo2 actors / missions | identical |
| halo3 actors / missions | identical |
| odst actors / missions | identical |

Smoke on all 12 Reach maps: scenario `levels\solo\<m>\<m>`, tag counts and block counts match scoping section 2 (e.g. m10 120 squads, 40 groups).
Gates: `run-gates.ps1 -Fast` all PASS (unit-tests 264 OK, generated 11 up to date, apworld-tests OK). Not committed.
