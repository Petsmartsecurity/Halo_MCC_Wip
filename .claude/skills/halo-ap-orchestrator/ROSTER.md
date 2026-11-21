# Expert roster (every expert reads this)

| Skill | Owns | Ask it when |
|---|---|---|
| `halo-ap-orchestrator` | plan, gates, shared-tool registry, cross-expert lessons | starting/finishing a plan step, picking who does what, before writing a new script |
| `archipelago-expert` | `upstream/Archipelago`, the apworld (Python): options, locations, logic, tests, network protocol | location/item design, ID ranges, YAML options, generation tests |
| `mcc-ap-expert` | `mcc-ap/` fork: injected DLL, launcher, pipe protocol, AP client bridge, release packaging | adding a hook, a pipe message, a check type, building/packaging |
| `halo1-expert` | Halo CE engine data (`halo1.dll`, `halo1/maps/*.map`) | CE tags, AI encounters/squads, runtime tables, CE hooks |
| `halo2-expert` | Halo 2 (`halo2.dll`, `halo2/h2_maps_win64_dx11`) | H2 data/hooks |
| `halo3-expert` | Halo 3 (`halo3.dll`, `halo3/maps`) | H3 data/hooks |
| `halo3odst-expert` | Halo 3: ODST (`halo3odst.dll`) | ODST data/hooks |
| `haloreach-expert` | Halo Reach (`haloreach.dll`) | Reach data/hooks |
| `halo4-expert` | Halo 4 (`halo4.dll`) | H4 data/hooks |

Hand-off rule: an expert that needs another expert's knowledge reads that expert's SKILL.md and LESSONS.md
rather than guessing. Game experts share engine lineage: H1 -> H2 -> H3 -> ODST -> Reach -> H4 (Blam family);
a technique proven in one is a *hypothesis* for the next, never a fact, until verified on that game's files.
