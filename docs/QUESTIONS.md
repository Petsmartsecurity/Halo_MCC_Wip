# Questions for the user

Open questions use a stated default until answered. Newest at the bottom. Answered ones keep their row for the record.

| # | Question | Answer (or default while open) | Asked / answered |
|---|---|---|---|
| 1 | **Upstream contributions.** We've fixed real upstream bugs: the apworld trailing-space names, the wrong game string and the filler return; the DLL's `completed[9]` stack overwrite; the pipe send race; the ambiguous `mission_complete` signature; and the unused, unsafe `load_level_solo` hook. Share them how? | **Answered: hold for now.** Nothing goes upstream until our fork is done (Phase 7); revisit then. | 2026-11-21 / 2026-11-21 |
| 2 | **Where the fork lives.** | **Answered: a private GitHub repo** as an off-machine backup. Nothing public until Phase 7. Repo names and the push are confirmed with the user first. | 2026-11-21 / 2026-11-21 |
| 3 | **Matching upstream's compiler.** Upstream builds with VS 2026 (toolset v145); we used VS 2022 (v143) via an override. | **Answered: install v145** (C++ workload into the existing VS 2026 Build Tools, ~3-5 GB), then drop the override. | 2026-11-21 / 2026-11-21 |
| 4 | **Who gets kill credit.** Kills by marines, vehicles or the environment? | **Answered: any death of a hostile counts** (ADR-001 section 6). Run 1 confirmed marine kills register. | 2026-11-21 / 2026-11-21 |
| 5 | **Scripted deaths.** Enemies killed by mission scripts (cutscenes, `ai_kill`, unit kill flag 0x20). | **Answered: they don't count.** (Erased enemies do, #9.) | 2026-11-21 / 2026-11-21 |
| 6 | **Telemetry difficulty.** Normal only, or also Legendary? | **Answered: also Legendary.** Telemetry doesn't record difficulty yet, so either the log gains a difficulty field or each session is labelled. | 2026-11-21 / 2026-11-21 |
| 7 | **Milestone sizes.** | **Answered: player's choice, not fixed.** YAML options so each player picks: squad (and encounter) checks on/off, first-kill-per-species on/off, and a slider for kills per milestone, alongside their difficulty. Playtests use 25 kills per milestone. Needs an ID scheme where any slider value maps to stable IDs (ADR-001 amendment). | 2026-11-21 / 2026-11-21 |
| 8 | **Flood infection forms.** They die through a "swarm" path the kill hook can't see (198 catalog checks retired). | **Answered: excluded for now.** Revisit after a Flood mission (c10 343 Guilty Spark) is in the telemetry. | 2026-11-21 / 2026-11-21 |
| 9 | **Erased enemies.** A script despawning a hostile enemy (`ERASE`). | **Answered: count them** (ADR-003 amendment). Run 1: 9 hostile erases in a10, 0 in b40. | 2026-11-21 / 2026-11-21 |
