# Questions for the user (review when you're back)

Work continues past these using the stated default. Answer any time; each default can be changed later.
Newest at the bottom.

| # | Question | Default I'm using | Asked |
|---|---|---|---|
| 1 | **Upstream contributions.** We've fixed real upstream bugs: the apworld trailing-space names, the wrong game string and the filler return; the DLL's `completed[9]` stack overwrite; the pipe send race; the ambiguous `mission_complete` signature; and the unused, unsafe `load_level_solo` hook. May I open PRs (or issues) on spencer2585/MCC-AP, or should we tell them in the AP Discord thread first, as their README asks? | Nothing sent upstream. | 2026-11-21 |
| 2 | **Where the fork lives.** Publish our own GitHub fork, or keep it local until Phase 7? | Local only. | 2026-11-21 |
| 3 | **Matching upstream's compiler.** Upstream builds with VS 2026 (toolset v145). We build with VS 2022 (v143) via an override. Want me to add the C++ workload to the VS 2026 Build Tools you already have, so builds match exactly? (~3-5 GB) | Keep v143. | 2026-11-21 |
| 4 | **Who gets kill credit.** A hostile enemy killed by your marines, a vehicle, or the environment counts as a kill (ADR-001 §6). Should only *your* kills count? | Any death of a hostile counts. | 2026-11-21 |
| 5 | **Scripted deaths.** Some enemies are killed by mission scripts (cutscenes, `ai_kill`), and some are silently deleted (`ai_erase`). Erased ones now count (see #9). Should script-killed ones count? | Script kills don't count; only deaths from damage. | 2026-11-21 |
| 6 | **Telemetry playthroughs (Phase 4).** Normal only, or also Legendary? Legendary spawns more enemies in many squads (e.g. b30: 180 Normal vs 221 Legendary). | Normal first; Legendary optional. | 2026-11-21 |
| 7 | **Milestone sizes.** Per mission: 10/25/50/100/200/400 kills, but only thresholds up to half the mission's Normal enemy count, plus "first <species> kill". OK, or would you like different sizes or more of them? | As described. | 2026-11-21 |
| 9 | **Erased enemies.** *Answered 2026-11-21: yes, count them.* A script despawning a hostile enemy (`ERASE`, e.g. clearing a zone you left) counts as a kill for milestones, species and later squad/encounter checks. Telemetry run 1: 9 hostile erases in a10, 0 in b40 (`docs/stage-reports/phase4-telemetry-run1.md`). Scripted `unit_kill` deaths still don't count (#5). | Erases count. | 2026-11-21 |
| 8 | **Flood infection forms.** They die through a separate "swarm" path the kill hook can't see, so they're excluded from every kill check (198 catalog checks retired, including 'first Flood Infection kill'). Counting them needs another hook. Want that later? | Excluded. | 2026-11-21 |
