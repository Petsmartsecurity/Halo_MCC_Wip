# Plan archive: completed phases and steps

Moved verbatim from `docs/PLAN.md` on 2026-11-26 (ponytail audit, trim to status + open items). Wording and status
marks are as they were when the step closed; open work continues in `docs/PLAN.md`.

## Phase 0 — Foundations ✅ (2026-11-21)
- [x] 0.1 Clone ponytail, Archipelago, MCC-AP (`upstream/`); fork on `mcc-ap/` `feature/killsanity`.
- [x] 0.2 Expert skills + roster + lessons protocol (`.claude/skills/`).
- [x] 0.3 Shared tools: sigscan, hook-pattern check, build fingerprint, gates. Baseline build 2025.08.16.178512.1.
- [x] 0.4 CE AI enumeration from the map files (`data/h1/actors.json`), layout self-checked against Invader.
- [x] 0.5 ADR-001 + append-only kill catalog (`data/h1/kill_catalog.json`: 384 encounters, 1,572 squads,
      45 milestones, 48 species checks). Revised after Phase 0 QA: 388 / 1,591 / 45 / 52 (`docs/stage-reports/phase0-qa.md`).

## Phase 1 — Toolchain + baseline reproduction (approved 2026-11-21)
- [x] 1.1 VS 2022 Build Tools (MSVC v143 + Win SDK 22621) via winget. [x] 1.2 Ghidra 12.2 + portable Temurin JDK 25 in
  `.toolchain/` (see `docs/TOOLCHAIN.md`).
- [x] 1.3 Download release assets `halo_mcc.apworld` (10 KB) + `HaloAP.zip` (3.2 MB) from spencer2585/MCC-AP Alpha-1.2.3
  into `upstream/release/`; import the apworld source into the fork under `apworld/`.
- [x] 1.4 Build the untouched fork (2026-11-21: all three binaries build; DLL/proxy match release sizes and
  every app string matches, launcher strings match except the PDB path). Original goal: build the untouched fork. **Done when:** the build succeeds and our DLL/launcher match the release's export
  tables and pipe strings (we only prove behaviour in Phase 4). Tier T1.

## Phase 2 — Robustness fixes the feature depends on ✅ (2026-11-21, fork d7ee0ff)
- [x] 2.1 Outbound check queue: unsent IDs are persisted per seed+slot and flushed on slot connect.
- [x] 2.2 Hardened pipe parsing (no throw on malformed `LOCATION_CHECKED`), with parser unit tests.
- [x] 2.3 (ADR-002: mission_complete extended, load_level_solo removed) Lengthen the two ambiguous halo1 signatures (`mission_complete`, `load_level_solo`) until they're unique.
  **Done when:** gates pass with 0 AMBIGUOUS rows for halo1. Tier T2 (it's injected code).

## Phase 3 — Reverse engineering CE kill detection (static) ✅ (2026-11-21; docs/research/h1-kill-path.md, 2 QA passes)
- 3.1 In Ghidra, find the actor/unit death path in halo1.dll (start from strings like `ai_kill`, `unit_kill`,
  `object_destroy` and the script function table that backs `ai_living_count`).
- 3.2 Find where the runtime actor stores its encounter and squad index, plus species/team.
- 3.3 Write signatures for each (unique, checked by gate) and document them in `docs/research/h1-kill-path.md`
  with addresses, disassembly excerpts and confidence. Tier T2.

## Phase 4 — Telemetry build + playthroughs (user plays, we analyse) — 4.1 ✅, 4.2 waiting on the user (docs/PLAYTEST.md)
- 4.1 Build a log-only DLL mode (`HALOAP_TELEMETRY=1`): logs spawn/death events as
  `mission, encounter, squad, actor type, difficulty, killer type` and sends **no** checks.

## Phase 5 — Feature implementation
- 5.1 DLL: kill hook -> per-mission tally -> `LOCATION_CHECKED: <id>` for milestones/species (then encounters/squads).
  Generated C++ table from `kill_catalog.json` (`tools/h1/gen_kill_table.py`, golden-tested).

- [x] 5.5 (QUESTIONS #6) Record difficulty in telemetry (`mission_load` field) so Legendary runs fold separately. CE reads the game globals short at +0x158 (unique signature, read-only under SEH) after the original BeginMissionLoad returns; Halo 2 lines get the same `difficulty` field from their `diff=` text; `kill_basis.py`/`reachability.py` group by it, logs without the field stay Normal (`docs/stage-reports/phase5.5-difficulty.md`). R: first Heroic/Legendary log to confirm the value names and the load timing.

- [x] 5.6 Count kills by actor, not by current squad (ADR-003 amendment 2): a death/erase counts iff its actor variant is a
  hostile countable variant of the mission (map-derived `data/h1/variant_teams.json` -> `Data/kill_map.h`), deduped by
  actor handle. Fixes dropped kills of migrated actors (a30 87 -> 166, a50 209 -> 305). Replay-tested on the real logs
  (`tests/test_kill_by_actor.py`); `reachability.json` gains `_counted_kills`. Report: `docs/stage-reports/phase5.6-kill-by-actor.md`.
  Open: squad/encounter checks need spawn-squad origin tracking (death-time squad is the destination).

- [x] 5.7 Log-only Flood infection-form (swarm) deaths: detour on unit_death (0xb04564, `feign == 0` and a swarm actor at obj+0x1FC)
  -> `SWARM:` pipe message -> launcher telemetry line `ev:"swarm"` only (no KillTracker, location or goal effect; uncounted
  species stay uncounted); `reachability.json` gains `_swarm_kills`. Gives the data to decide a later Flood-infection check.
  Unverified at runtime until the next Flood-mission playtest (R items in `docs/research/h1-kill-path.md` "Swarm deaths (5.7)").
  Report: `docs/stage-reports/phase5.7-swarm.md`.

- [~] 6.R CE multiworld-ready (2026-11-24; user decisions on kill checks; report `docs/stage-reports/phase6-release.md`)
  - [x] Measured per-run basis (`tools/h1/kill_basis.py` -> `data/h1/kill_basis.json`, gate `kill-basis`; generated into apworld + launcher). Normal measured;
    Heroic = Normal, Legendary = Normal scaled down where the map has fewer enemies (PROVISIONAL, documented in the option).
  - [x] Options: `kill_milestone_interval` 0..100, `kill_milestone_max_percent` max 80 (default 80), `kill_milestone_progression_percent` (default 50, above it
    filler-only), `kill_difficulty` + heroic. Data package only grew; CE golden re-captured only for the kill cases (explained in the report).
  - [x] Infection forms: `kill_infection_interval`, ID block `(200 + mission_no)`, ADR-001 Amendment B, KillTracker `OnSwarm`, agreement test. Missions with data: c20, c40, d20, d40.
  - [x] Halo 2 gated: `h2_enabled` raises OptionError unless `HALOAP_EXPERIMENTAL=1` (tests set it); hidden from the template.
  - [x] Multiworld generation tests (2-4 slots, ChecksFinder / APQuest / Bumper Stickers / Yacht Dice, full + minimal): always filled and beatable.
  - [x] `tools/package-release.ps1` -> `dist/HaloAP-release/` (neutral PDB + source paths via `mcc-ap/Directory.Build.props`, binary scan, apworld zip, template YAML,
    `docs/FRIENDS-SETUP.md`); release label 1.2.3-killsanity.1 (apworld manifest 1.2.10: AP wants three integers). Gate `release-package`.

- [x] 8.H2.0 Scoping (`docs/research/h2-scoping.md`). Downloads proposed there need the user's OK.
- [x] 8.H2.1 `tools/h2/maplib.py` cache reader + tests (`docs/stage-reports/phase8-h2-1-maplib.md`). [ ] 8.H2.2 tag definitions (needs a download).
- [x] 8.H2.3 AI enumeration (+ character tag_index for runtime mapping) (`data/halo2/actors.json`, `docs/stage-reports/phase8-h2-3-enum.md`). [x] 8.H2.4 Ghidra halo2.dll static RE (`docs/research/h2-kill-path.md`; hook actor_died 0x624b20, runtime telemetry still needed).
- [x] 8.H2.5 Decision: we build base support (user 2026-11-22; ADR-004, which also folds in QUESTIONS #12).
- [x] 8.H2.6a `tools/h2/` generated mission + chapter table (`data/halo2/missions.json`: MCC order, titles, script use).
- [x] 8.H2.6b apworld multi-game refactor + H2 missions/chapters (T2 QA `docs/stage-reports/phase8-h2-6-qa.md`: M2, M3, m2-m5 fixed; m1 pre-existing, kept).
- [x] 8.H2.7a Static RE: mission load, engine vtable, game_won, chapter title (`docs/research/h2-base-hooks.md`). Tier T2.

- [x] 8.H2.9 Halo 2 skull research DONE 2026-11-24 (`docs/research/h2-skulls.md`, `docs/stage-reports/phase8-h2-9-skulls-research.md`): 15 hidden skulls (7 Legendary-only), claim hook `skull_claim` 0x6ef410, forcing via `skull_apply_opts` 0x38a00; design IDs 202021..215021 + items 92000+bit. [x] 8.H2.9b generator + apworld + observe-only claim log DONE 2026-11-24 (`docs/stage-reports/phase8-h2-9b-skulls.md`: `tools/h2/build_skulls.py` -> `data/halo2/skulls.json`, options `h2_skullsanity`/`h2_legendary_skulls`/`h2_skulls_required`, DLL observers on skull_claim + claim_notify (both IWHBYD paths, M1) + skull_apply_opts (mask and active array before/after, M2), `tools/h2/summarize_telemetry.py`, PLAYTEST step 5; T2 QA GO, 0 major, 7 minors for 9c in `phase8-h2-9b-skulls-qa.md`; packaged in dist/HaloAP-playtest 2026-11-24, DLL byte-identical to x64/Release); [ ] 8.H2.9c checks + forcing after the runtime items R1-R3. QA (`phase8-h2-9-skulls-qa.md`): GO for 9b, 9c NO-GO until M1 (IWHBYD n=5 also unlocks via 0x73dd30 claim_notify: log both paths in the observe build) and M2 (forcing off must call skull_set_active(id,0) after 0x38a00; the mask alone cannot clear an active skull) are handled. User (QUESTIONS #16): Legendary-only skulls = YAML option, off by default; separate per-game skull items; `all` tier mirrors CE.

- [x] 6.G `goal_mode` (QUESTIONS #13) DONE 2026-11-24 (apworld + launcher + tests; T2 QA GO, 0 major, docs/stage-reports/phase6-goal-mode-qa.md; report docs/stage-reports/phase6-goal-mode.md): per_game = each final finishes its game (sends that game's remaining checks), win when all enabled
  games are finished; one_final = pooled checks, one final picked from the enabled games' finals wins the run. apworld + launcher GOAL; T2 QA.
- [x] 6.E CE set chosen by the user (QUESTIONS #15): Heavy Gravity + Slow Motion retired from generation (golden effects_on / effects_traps_only re-captured, 12 cases; all other 84 unchanged).
- Shields Down damage hit (2026-11-25) reverted after QA B1 (`item-effects-shields-down-qa.md`): HS tag args need the scenario references block. Keeping shields down goes to phase B (native shield recharge/stun timer write on the frame hook).

- [x] 6.E-B research DONE 2026-11-25 (`docs/research/item-effects-phase-b.md`, `docs/stage-reports/item-effects-b-research.md`): natives via an HS gateway hook; ammo/overshield/camo/shields-down-hold are tag-free natives (10/10 maps); runtime tag injection not feasible, load-time merge 3-5 weeks ~40 % (spike 4.6 first); fallback lists cover 27/40 weapon cells. Next: 6.E-B1..B5 (needs user answers, see report).

- [x] 8.H3.0 Scoping, maplib, actors/missions data, kill-path static RE (`docs/stage-reports/phase8-h3-0.md`).
- [x] 8.H3.1 Base hooks static RE: mission load/difficulty/revert/restart/quit/engine channel, 26 unique signatures (`docs/research/h3-base-hooks.md`, `docs/stage-reports/phase8-h3-1-base-hooks.md`, `data/halo3/h3_base_hooks.json`). Needs runtime (R): path text, revert/restart sequences, lock behaviour. QA GO for the observe-only build (`phase8-h3-1-base-hooks-qa.md`, minors: code-13 pre-load notify, classify the 7 callers of 0x12e4fc before using it as a lock point, checkpoint continue = fresh load).

## Decisions (user, 2026-11-21)
- Phase 1 installs/downloads approved. Kill credit = on kill. The user will do the Phase 4 telemetry playthroughs.

- QUESTIONS #1-9 answered (2026-11-21): hold upstream sharing; private GitHub backup; install toolset v145; any
  death counts; script kills don't; erases do; Legendary telemetry too; kill checks are player options (5.4);
  Flood excluded for now.

## Deferred (user, 2026-11-25)
- Weapon tag merge (sniper into a10, `docs/research/spike-sniper-a10.md`, offline step done d82dc7a): stages A and B deferred until kill checks work in every game. Cross-game check (`docs/research/weapon-spawn-cross-game.md`): merging is effectively CE-only; other games use fallback pools + native powerups.
- 2026-11-25: effects phase B (QA GO, M1 fixed 744bda3) and 5.5 difficulty (QA M1 fixed 6a5d2cb: log p4 before the original) packaged in dist/HaloAP-playtest and dist/HaloAP-release; new effects seed AP_01958976272559425270.
- 2026-11-25: 8.H3.2 Halo 3 observe-only build QA GO (`phase8-h3-2-observe-qa.md`, 5 minors) packaged in both dist folders. First H3 session: confirm all 11 missions show in the menu (QA m1: the CE mission-select filter only re-runs unfiltered for <=8 or >20 allocs; H3's 11 = 22 is safe, but Reach's 10 missions would be filtered: fix before Reach), and actor lines without `salt=bad`. Minors m2-m5 (summariser continue/erase counts, actor read bound, stale MinHook entries) before 8.H3.3.
- 2026-11-25: Universal Tracker support (8cc0416; QA GO `phase6-tracker-qa.md`, minors m1-m4: same-seed RNG claim false with random final + effects (logic unaffected), old-seed test thin, test env leak, two skullsanity combos untested) packaged in dist/HaloAP-release. Seeds generated before 8cc0416 track with default kill/skull settings: generate a new seed. Untested with the real UT client.
