# Expert roster (every expert reads this)

| Skill | Owns | Ask it when |
|---|---|---|
| `halo-ap-orchestrator` | plan, gates, shared-tool registry, cross-expert lessons | starting/finishing a plan step, picking who does what, before writing a new script |
| `archipelago-expert` | `upstream/Archipelago`, the apworld (Python): options, locations, logic, tests, network protocol | location/item design, ID ranges, YAML options, generation tests |
| `mcc-ap-expert` | the AP build: `mcc-ap/` DLL + launcher + apworld options/version gates, DeathLink system, gates, release, seeds/test rooms, crash dumps | adding a hook/option/pipe message, packaging, running a playtest room, diagnosing a crash |
| `halo1-expert` | Halo CE engine data (`halo1.dll`, `halo1/maps/*.map`) | CE tags, AI encounters/squads, runtime tables, CE hooks |
| `halo2-expert` | Halo 2 (`halo2.dll`, `halo2/h2_maps_win64_dx11`) | H2 data/hooks |
| `halo3-expert` | Halo 3 (`halo3.dll`, `halo3/maps`) | H3 data/hooks |
| `halo3odst-expert` | Halo 3: ODST (`halo3odst.dll`) | ODST hub/flashbacks, level_advance completion, hooks |
| `haloreach-expert` | Halo Reach (`haloreach.dll`) | Reach hooks, the R10 crash lesson, skulls, next steps A/B/K/FX/SK |
| `halo4-expert` | Halo 4 (`halo4.dll`) | H4 data/hooks |

Hand-off rule: an expert that needs another expert's knowledge reads that expert's SKILL.md and LESSONS.md
rather than guessing. Game experts share engine lineage: H1 -> H2 -> H3 -> ODST -> Reach -> H4 (Blam family);
a technique proven in one is a *hypothesis* for the next, never a fact, until verified on that game's files.
