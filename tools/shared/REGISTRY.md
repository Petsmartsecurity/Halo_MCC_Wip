# Shared tool registry (check here before writing a script)

| Tool | Scope | What it does | Test |
|---|---|---|---|
| `tools/shared/sigscan.py` | any PE (all games, MCC exe) | offline IDA-style byte-pattern scan, returns RVAs | `tests/test_sigscan.py` |
| `tools/shared/check_mod_patterns.py` | all games | every hook signature (string or byte-array+mask) must match exactly once **in the module its file scans** | gate `hook-patterns` |
| `tools/shared/check_hardcoded_offsets.py` | all games | hard-coded RVAs must be in `data/hardcoded_offsets.json` and re-verified for the installed build | gate `hardcoded-offsets` |
| `tools/shared/check_catalog.py` | any game with a `build_catalog.py` | catalog is fresh and append-only vs git HEAD | gate `h1-catalog`, `tests/test_check_catalog.py` |
| `tools/shared/build_fingerprint.py` | all games | sha256 of every game module + build_tag + the 15 H2 campaign maps (`h2map:*`), diffed against `data/build_fingerprint.json` | gate `build-fingerprint` |
| `tools/shared/ghidra_sig.ps1` + `ghidra/DumpSig.java` | any PE (all games) | headless Ghidra disassembly at RVAs; prints update-proof signatures (wildcards address-carrying operands incl. RIP-relative) | used for PLAN 2.3. Known limit (fails safe as MISSING, never a wrong match): doesn't yet wildcard base-relocated imm64 or image-relative SIB disp32 (Phase 2 QA m6) |
| `tools/shared/ghidra_analyze.ps1` | any PE | full auto-analysis into a persistent project `re-projects/<name>` (CE: ~11 min) | — |
| `tools/shared/ghidra_query.ps1` + `ghidra/Decompile.java`, `ghidra/XrefsTo.java` | any analyzed project | decompile + callees/callers at RVAs; list functions referencing a global | used for Phase 3 |
| `tools/build-mod.ps1` | mod | MSBuild of the fork (toolset v143 override) | gate `mod-build` |
| `tools/build-native-tests.ps1` | mod | builds + runs `mcc-ap/tests/*.cpp` with MSVC | gate `native-tests` |
| `tools/run-ap-tests.ps1` | apworld | fork's apworld tests in the AP worktree | gate `apworld-tests` |
| `tools/run-gates.ps1` | project | runs every gate, one line each | — |
| `tools/h1/maplib.py` | Halo CE only | read-only CE cache-file reader (tags, reflexives) | `tests/test_h1_enum.py` |
| `tools/h2/maplib.py` | Halo 2 MCC only (campaign maps) | read-only `daeh` v13 reader: EOF chunk table + zlib/stored inflate, tag index/names, tag lookup, reflexive/element read, cstr. Nothing game-agnostic yet: `parse_chunk_table`/`inflate_chunks` are H2-MCC-specific; the reflexive helper (`{count,offset}`) differs from CE `{count,ptr,0}` | `tests/test_h2_maplib.py` |
| `tools/h2/xmldef.py` | Halo 2 MCC (read of upstream/Assembly Halo2MCC XML; the XML reader/size-check is game-agnostic for any Assembly plugin set) | field offsets/widths from Assembly plugin XML; declared vs computed element size + overlap check | `tests/test_h2_enum.py` |
| `tools/h2/enum_actors.py` | Halo 2 MCC only | squad groups/squads/starting locations/zones per campaign map, team resolved via char->unit, hostile/friendly/other/unknown class -> `data/halo2/actors.json`. Game-agnostic part: only the JSON shape idea (per-mission squads with normal/legendary counts) shared with `data/h1/actors.json`; keys differ (`insane` = legendary) | golden test `tests/test_h2_enum.py` |
| `tools/h2/build_missions.py` | Halo 2 MCC only | MCC `Halo2.json` campaign list + per-map scenario cutscene titles (English text from the map's locale table) + script scan (`cinematic_set_title`, reachable scripts) -> `data/halo2/missions.json` (missions, chapters with stable k, exclusions with reasons). Game-agnostic part: none yet (script-node walk is H2-MCC layout) | golden test `tests/test_h2_missions.py` |
| `tools/h2/h2_symbols.py` | Halo 2 only (pattern of `tools/h1/ce_symbols.py`) | re-resolves `h2_observe.cpp`'s signatures, RIP anchors and call-site facts (unit_die -> actor_died kill return, game_start_for_map -> game_start load return, game_start caller count) on halo2.dll, compared with `data/halo2/h2_symbols.json` (`--write` after a verified MCC update) | gate `h2-symbols`, `tests/test_h2_symbols.py` |
| `tools/h2/gen_apworld_missions.py` | Halo 2 (pattern like `tools/h1/gen_apworld_kills.py`) | `missions.json` -> apworld `data/halo2_location_data.py` (IDs per ADR-004: `200000+1000n`, chapter `+10+k`), `--check` | gate `h2-missions`, `tests/test_gen_apworld_missions.py` |
| `tools/h1/tagdef.py` | Halo CE only | field offsets from Invader JSON defs, self-checked against declared sizes | `tests/test_h1_enum.py` |
| `tools/h1/enum_actors.py` | Halo CE only | encounters/squads/spawns/teams per mission -> `data/h1/actors.json` | golden test |
| `tools/h1/variant_index.py` | Halo CE only | actv tag index -> species (`variants.json`) and -> (name, default team) (`variant_teams.json`, via `enum_actors.variant_teams`); feeds the launcher hostile-variant sets | `tests/test_kill_by_actor.py`, `tests/test_kill_ids_agree.py` |
| `tools/h1/build_catalog.py` | Halo CE (pattern reusable) | append-only kill-check catalog per ADR-001 -> `data/h1/kill_catalog.json` | `tests/test_build_catalog.py` |

Promotion rule: when a second game needs a CE-only tool's logic, lift the game-agnostic part into
`tools/shared/` (e.g. `build_catalog.build()`'s append-only ID allocator) and leave a thin per-game wrapper.
