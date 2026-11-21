# Halo CE (MCC) kill path — research notes

Binary: `halo1.dll`, build 2025.08.16.178512.1 (`data/build_fingerprint.json`), image base 0x180000000.
All addresses are RVAs. Confidence: **V** = verified in disassembly/decompile (Ghidra 12.2, project `re-projects/halo1`),
**H** = hypothesis from code shape, **R** = needs a runtime check (Phase 4 telemetry).
Reproduce any line with `tools/shared/ghidra_query.ps1 -Name halo1 -Program halo1.dll -ScriptArgs <rva>`.

## 1. HaloScript function table (V)
Entry: `[u64 return type][char* name][parser 0xbfbc30][evaluate fn]...` in `.rdata`.

| Script function | Entry @ | Evaluate | Implementation |
|---|---|---|---|
| `ai_living_count` | 0x1890750 | 0xb1cfc0 | 0xbfd308 `ai_index_count(ai_index, mode)` |
| `ai_strength` | 0x1895ea8 | 0xb1d064 | (same family) |
| `ai_kill` | 0x1893b68 | 0xb1bc2c | 0xbfceb4: iterate actors of ai_index, call 0xc03f58 per actor |
| `ai_erase` | 0x18902f0 | 0xb1bcbc | 0xbfcf1c -> 0xbccaec |
| `unit_kill` | 0x18949a8 | 0xb1a828 | sets kill flag 0x20 on unit (+0xC2 from the typed pointer) |

## 2. AI index encoding (V, from 0xbfd308 / 0xbfc928 / 0xbfcf1c)
`ai_index = encounter (bits 0-15) | sub-index (bits 16-23) | kind (bits 30-31)`. Kind 0 = encounter. Kind 1
indexes the platoon (0x0C) array and kind 2 the squad (0x20) array (corrected after Phase 3 QA #7; name parser
0xbfbc30 not yet checked). `0xFFFFFFFF` = none.

## 3. Runtime tables (V; squad/platoon rows corrected by Phase 3 QA #7, evidence 0xbe07c8 + 0xbdfb54)
| Global | What | Element | Fields used |
|---|---|---|---|
| `DAT_181c55c78` (RVA 0x1c55c78) | scenario tag pointer | — | +0x42C = encounter count (**matches Invader's `Scenario.encounters` offset 0x42C**) |
| `DAT_1829e0810` (0x29e0810) | encounters (blam data array: +0x34 = offset to elements) | 0x58 | **+4 first squad, +6 squad count**, +8 first platoon, +10 platoon count, +0x18 total, +0x28 living count, +0x2A living swarm, +0x30 strength (float) |
| `DAT_1829e0820` (0x29e0820) | **squads** (flat, indexed `enc.+4 + squad`; built from tag squads @+0x80, 0xE8 each) | 0x20 | +0x16 total, **+0x18 living**, +0x1A swarm living, +0x1C strength |
| `DAT_1829e0818` (0x29e0818) | platoons (flat, indexed `enc.+8 + platoon`; from tag platoons @+0x8C, 0xAC each) | 0x0C | +2 total, +4 living, +6 swarm living, +8 strength |
| `DAT_182a06e68` (0x2a06e68) | actors (data array) | 0x66C | +6 flags (bit0 = swarm), +0x10 unit object handle, +0x18 swarm unit list, **+0x28 encounter datum handle (mask `& 0xFFFF`)**, **+0x2E squad (short)**, +0x30 platoon (short, often -1), +0x4C actor_variant tag handle |
| `DAT_181c42248` / `DAT_182d9cdf8` | object header table (0x0C entries, +8 = offset) / object pool | — | obj+0x1F4 actor index, obj+0x1FC swarm actor, obj+0xF6 kill flags (0x20 kill, 0x40 silent), obj+0x34C/+0x34E last encounter/squad, obj+0x424 last damage owner (H) |
| `DAT_1829e07e8` | ai globals | — | byte 0 bit 1 = AI active |

## 4. Death and removal paths (V unless marked)
- **`0xb04564` unit death handler** (callers 0xb03cd4, 0xb02f58, 0xafbe54). If the unit has an actor (unit field
  +0x70*4), it calls **`0xc040cc` actor_died(actor_index)**; a "swarm" actor slot (+0x72*4) gets 0xc044c8 instead.
- **`0xc040cc` actor_died(actor_index)** (H, strongly supported): reads the actor_variant (+0x4C). It randomizes the
  dropped weapon's loaded/ammo amounts from variant fields +0x1D8..+0x1E2 (Invader: "drop weapon loaded/ammo"). It
  detaches the actor (0xc033a8) and recounts its encounter (0xbe12a4).
- **`0xc044c8`**: removes one member of a **swarm** actor (Flood infection forms) and detaches the actor once the swarm
  is empty, with no weapon drop. Swarm deaths go this way, **not** through actor_died (QA #2). Counting infection forms needs
  this path or a 0xb04564 hook; otherwise exclude the species.
- **`0xc03ea8` actor_erase(actor_index, ...)**: **calls actor_died, then deletes the object.** Callers: 0xbccaec
  (`ai_erase` implementation), 0xbccbe8, 0xbcce50, 0xc04520, 0xc04b2c. So **erased actors also go through
  actor_died**, and the kill hook must ignore calls made inside actor_erase.
- **`0xc03f58` actor_kill(actor_index, silent, no_notify)** (`ai_kill`): sets the unit's kill flag and **detaches the
  actor first**, so by the time the unit dies it has no actor and actor_died never fires. Script `ai_kill` victims therefore
  never count (QA #5; matches QUESTIONS #5's default). `unit_kill` on an AI unit and the 0xccfdd4 path still reach it.
- **`0xb04990`**: network-replicated unit death (co-op client); same died/delete split (R: co-op behaviour).
- **`0xbe12a4` encounter_recount(encounter)**: zeroes, then recomputes, the encounter/squad/platoon living counts
  and strength from the live actors. Runs after every death/delete.

## 5. Signatures (V: unique in halo1.dll, checked with tools/shared/sigscan.py)
- actor_died 0xc040cc, unique at 32 tokens:
  `48 89 5C 24 18 89 4C 24 08 55 56 57 41 54 41 55 41 56 41 57 48 83 EC 20 48 8B 05 ? ? ? ? 0F B7 D1 4C 69 C2 6C 06 00 00 4C 63 58 34`
- actor_erase 0xc03ea8, unique at 29 tokens:
  `48 89 5C 24 08 48 89 6C 24 10 48 89 74 24 18 57 48 83 EC 20 48 8B 05 ? ? ? ? 40 8A EA 44 0F B7 C1 4D 69 C8 6C 06 00 00 48 63 78 34 49 03 C1 8B F1 48 03 F8 F6 47 06 01`
Both embed `imul ..., 0x66c` (actor size), so a layout change makes the signature fail instead of matching stale code.
The actor-table global is read RIP-relative from inside each function (wildcarded), so the hook can find it at
runtime from the matched address instead of hard-coding 0x2a06e68.

## 6. Still open (Phase 4 telemetry answers these)
- R: every kill type (headshot, grenade, vehicle splatter, fall, Flood infection-form pop, plasma stick) reaches
  0xb04564 -> 0xc040cc exactly once.
- R: script `unit_kill` on AI units still reaches actor_died; telemetry logs obj+0xF6 & 0x60 to measure it.
- R: Flood infection-form (swarm) deaths go through 0xc044c8, not actor_died.
- V (QA #8): squad +0x16 "total" counts alive + dead + erased; it drops only on object delete or migration.
  `total > 0 && living == 0` is a fair "squad cleared" test. A squad whose last member is erased or migrated gets no
  death event.
- R: co-op client behaviour (0xb04990), vehicle-driver deaths, Flood reanimation (feign path).
- Damage owner for "player-only credit" (QUESTIONS #4): not located yet. The unit death handler's callers
  (0xb03cd4, 0xb02f58, 0xafbe54) are the place to look.
