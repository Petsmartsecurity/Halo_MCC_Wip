# Plan: kill checks ("killsanity") for MCC-AP

Goal: killing enemies sends Archipelago checks, reliably, starting with Halo CE, then the other MCC games. Design:
`docs/decisions/` (ADR-001 kill IDs, ADR-002 signatures, ADR-003 kill credit, ADR-004 Halo 2 base, ADR-005 effects).
Completed phases and steps (0-3, 4.1, 5.1, 5.5-5.7, 6.R detail, H2/H3 done rows, old decisions): `docs/PLAN-archive.md`.
Review tiers: T1 = gates + orchestrator diff read; T2 = T1 + Opus QA (rules in the orchestrator skill). Stage reports
(`docs/stage-reports/<id>.md`) only for T2 steps. Ponytail audit and its follow-ups: `docs/stage-reports/ponytail-audit-2026-11-26.md`.

## Status (2026-11-26)
- CE killsanity is multiworld-ready and packaged (`dist/HaloAP-release`, 1.2.3-killsanity.1; `docs/FRIENDS-SETUP.md`):
  milestone / species / infection-form kill checks, difficulty-aware basis, `goal_mode`, effect items, Universal Tracker.
- Halo 2 and Halo 3 ship observe-only (telemetry, no checks); H2 seeds stay behind `HALOAP_EXPERIMENTAL=1`.
- Gate: `powershell -File tools/run-gates.ps1` (full, before commit) / `-Fast` (iterating). Weapon-merge spike: git tag `spike-sniper-a10`.

## Next
1. Ponytail audit leftovers: finding 4 (turn the H2/H3 observers off unless telemetry is requested: one `OBSERVE:1` pipe flag),
   finding 10 (when Reach starts, lift the shared parts of `tools/h2|h3/enum_actors.py`, `build_missions.py` to `tools/shared/`).
2. ODST observer on the shared `module_observer` + a `SPECS` entry in `tools/shared/check_hooks.py`; then Reach, H4.
   **Solo build (user away 2026-12-02..):** 8.ODST.R1 base-hooks research (halo3odst.dll: the 15 game-state hooks that do not
   transfer from H3) -> QA -> 8.ODST.O observe build (module_observer SPECS, ADR-007 shared layer) -> QA -> observe playtest
   sheet ready (user runs it later) -> 8.ODST.A apworld ODST row (experimental, ADR-007 "row plus data") -> QA. Then, if no
   playtests are being worked: 8.REACH.0 scoping (same template as h3-scoping). H3 B3 playtest is ready and waiting
   (`playtest/PLAYTEST-h3-locking-2026-12-02.md`, server port 38282).
   Done while away: ODST R1/A/O (commits fcf74d6, f5973ae, 4de6ec8); combined next-session sheet `playtest/PLAYTEST-next-session.md`.
   Reach (`docs/research/reach-scoping.md`, QA GO-with-fixes): 8.REACH.1 shared-tools lift + maplib Reach mode -> 2 data
   (actors/missions) -> R1 hooks research -> O observe build -> A apworld row (unreleased until O's session) -> B locking/checks
   (ADR-007 Reach addendum first) -> K kills -> FX effects. Questions #22/#23 defaults applied.
   Done while away: 8.REACH.1 (a3b84ad), 2 (ce1da3f), R1 (8ecd5af), O (aa4fa40); questions #19-#27 logged with defaults.
   Waiting on the user: the combined session `playtest/PLAYTEST-next-session.md` (H3 locking, ODST observe, Reach observe),
   then 8.REACH.A (apworld row, unreleased until the Reach observe session confirms the chapter list).
   User answers 2026-12-02 (QUESTIONS #19-#27): two change plans. #19 (C): ODST hub gets NO Complete location -> small 8.ODST.A
   follow-up (drop it, update test_odst). #23: Reach skulls ship in the FIRST Reach release -> add 8.REACH.SK (skull research +
   skullsanity, like H2's 8.H2.9) before Reach leaves experimental.
   Before Reach: the CE mission-select filter only re-runs unfiltered for <=8 or >20 allocs (H3's 11 missions are safe,
   Reach's 10 are not; H3-2 QA m1).
3. **Resumed (user 2026-12-01): Halo 3 as a full game first (missions, locking, completion checks), then kill checks, then effects; built
   shared with ODST (same engine), Reach after. Co-op effects test deferred.** Steps: 8.H3.B0 base-support design (H3 + ODST shared
   layer, ADR) -> B1 apworld H3 game (experimental) -> B2 DLL/launcher locking + completion -> B3 user playtest -> 8.H3.K kills (scan
   basis, allegiance hostility) -> 8.H3.FX effects (ADR-006 column). Before B2: the observe session below and minors m2-m5. Halo 3: first user session on the observe build (all 11 missions in the menu, no `salt=bad` actor lines), then H3 minors
   m2-m5 (summariser counts, actor read bound, stale MinHook entries) before 8.H3.3 (checks). H3-1 minors: code-13 pre-load
   notify, classify the 7 callers of 0x12e4fc before using it as a lock point, checkpoint continue = fresh load.
4. Halo 2: user session `docs/PLAYTEST.md` "Halo 2 observe-only session"; fold with
   `python -I tools/h2/summarize_telemetry.py <jsonl>`, confirm h2-base-hooks section 9, then 8.H2.7c (locking + checks).

## User to-dos (2026-12-06)
- [x] (045a999) Say in the repo (README, FRIENDS-SETUP, the all-games slot `playtest/multiworld-all-games/Halo.yaml`) that "every game"
      / "all supported games" does NOT include Halo 4.
- [x] Add Halo Reach as a game option in the apworld (`reach_enabled` + final mission; 8.REACH.A done, QA GO, still experimental).
      Next: 8.REACH.B (locking/checks). Done-criteria for 8.REACH.B and 8.ODST.B (QA m1): the launcher's `GameProgress` goal must
      count the Reach / ODST final, or a CE+Reach / CE+ODST per_game seed sends GOAL after CE's final alone.
      **8.REACH.B built 2026-12-08 (local commit, unpushed, launcher 1.2.15, experimental): Reach locking + completion + chapter checks +
      goal (CE+Reach per_game test); report `docs/stage-reports/phase8-reach-B.md`; needs Opus QA (T2) and the Reach lock playtest. The
      ODST half of the goal criterion is still open (8.ODST.B).**
      **8.ODST.B built 2026-12-09 (local commit, unpushed, launcher 1.2.18, experimental, unplaytested): ODST locking (queued-path NULL, hub always open,
      Firefight untouched, non-queued locked load log-only), completion checks for the 8 pool missions from `level_advance`, hub beacon checks
      (`ODST_BEACON:<k>`, option-gated), `Game::Odst` in the launcher goal (CE+ODST per_game test), ADR-007 ODST B addendum; report
      `docs/stage-reports/phase8-odst-B.md`; left out as H/U: chapter checks (none in the apworld), audio logs (never seen), quit injection (QUESTIONS #41). Needs Opus QA (T2) + playtest.**
      **8.REACH.SK2-SK4 built 2026-12-08 (local commit, unpushed, launcher 1.2.16, experimental): Reach skull items (96000 + MCC bit), skull-run checks
      (any_mission 600101..14 by default; per-mission modes B + 100 + i), the skull lock in the game_start detour (options-gated, validated, read back,
      switchable with `reach_skull_force=0|1|2` in haloap_config.txt), start-and-win capture S & W -> REACH_SKULL_RUN -> locations, observe fields F1-F4 /
      F2b / F4b + the skull_enable hook (12 hooks, 20 patterns). Report `docs/stage-reports/phase8-reach-SK.md` (playtest steps for the Thursday session);
      QUESTIONS #35; the bit table stays H until that session; needs Opus QA (T2/T3: the first game-memory write on Reach).**
      **8.REACH.SK QA fixes (857e128, local): run-check locations EXCLUDED (`REACH_SKULL_RUNS_OK`), run checks follow the lock, junk config = OFF, QUESTIONS #36.**
      **8.REACH.K built 2026-12-08/09 (local commit, unpushed, launcher 1.2.17, experimental, NOT playtested): Reach milestone kill checks (game 6, nine pool missions, Lone Wolf / Firefight none),
      scan basis (crew-less excluded, #27), all milestones EXCLUDED until the kill playtest (`KILL_PROGRESSION_OK`), DLL KILL / ERASE from `reach_observe.cpp` via `gen3_kill_logic.h`
      with a SQUAD-list hostility row (team / character offsets are U), erase-worker anchor 0x6aa324. ADR-010 Amendment 1, report `docs/stage-reports/phase8-reach-K.md`, QUESTIONS #37; Opus QA GO-with-fixes (`phase8-reach-K-qa.md`); **QA fixes done 2026-12-09** (Nightfall measured basis 156 / 181, other missions scaled provisionally, #39; minors m1-m7; addendum in the QA report).**
      **8.REACH.FX built 2026-12-09 (3 local commits R0 d560b30 / R1 d48e95b / R2, unpushed, experimental, NOT run in a game): Reach effect items. R0 gate `reach-effect-commands` (tools/reach, baseline `data/reach/effect_commands.json`); R1 Tier A cells Medkit / Invulnerable / Moon Gravity / Shields Down
      (HaloScript through the gen3 post channel, every statement co-op guarded, fail-closed channel probe, alive gate, revert undo, m45 gravity hold, every post logged); R2 the six timed skulls via `skull_enable` (`reach_skull_live.*`, owned = bit of the start mask,
      records dropped at mission end). `EFFECT_SUPPORT` + REACH for the 10 slots: a CE+Reach seed gets exactly those (ADR-006 intersection kept, option text says so). ADR-006 amendment, report `docs/stage-reports/phase8-reach-FX.md`, QUESTIONS #38 (defaults) + #40 (build choices).
      Top risk: the gen3 post channel's first real caller (DeathLink R-G3-3 also open): try Medkit first. Playtest sheet (FX.R3) is the orchestrator's.**
- [x] (audit: `docs/research/experimental-audit.md`) Find out what is still "experimental" about Halo 2, Halo 3 and ODST (the `HALOAP_EXPERIMENTAL=1` gate in
      `generate_early.py`; its messages look stale, e.g. H3 "no launcher or DLL side yet" after the locking playtest passed)
      and list what each needs to leave the gate. Result: H3 closest (D9-with-unlocked-next + final/goal run, gate text);
      ODST and H2 are observe-only in the DLL (no locking, no checks sent) -> need 8.ODST.B / 8.H2.7c first. **Never put
      H2 or ODST in a real multiworld until then** (their locations can never be collected).
- [ ] Kill checks for every game (today CE only): plan `docs/research/kills-all-games.md` (8.KILL.0 shared refactor, then
      8.H3.K, 8.H2.K, 8.ODST.K, 8.REACH.K; 9 open questions with defaults). **8.KILL.0 done** (9b0654f, ADR-009, QA GO).
      **8.H3.K done 2026-12-07 (ab060dc + QA fixes 27d2c15, ADR-010, report `docs/stage-reports/phase8-h3-K.md`, QA GO-with-fixes `phase8-h3-K-qa.md`); H3 kill milestones are EXCLUDED (filler only, `KILL_PROGRESSION_OK`) until the H3 kill playtest passes**: H3 milestone kill
      checks (experimental, launcher >= 1.2.14); the 8.KILL.0 QA minors are done (game from the mission code, per-game progression cap, ODST/Reach in
      `GameOfLocation`, apworld test with a 2nd kill game). Next: 8.H2.K, 8.ODST.K, 8.REACH.K.
      Halo 3 experimental exit: playtest sheet `playtest/PLAYTEST-h3-release-2026-12-07.md` (seed `playtest/seed-h3-release`).

## Open steps
- 4.2 User plays each CE mission once on Normal (ideally Legendary) with telemetry -> `data/h1/telemetry/`; 4.3 tag every
  catalog row `seen`/`not_seen`/`excluded` (`tools/h1/reachability.py`). Squad/encounter checks (5.2/5.3 remainder, 5.4
  options) need 4.3 and spawn-squad origin tracking (death-time squad is the destination).
- 6.1 apworld WorldTestBase across every option combo + seeded smoke tests; 6.2 local end-to-end with a scripted pipe client;
  6.3 in-game soak by the user (regression list `docs/qa/regression.md`); 6.4 Opus review of the full fork diff vs upstream (T2).
- 6.R not done: (Heroic/Legendary telemetry optional since 2026-11-28: scan fallback, see Decisions); a Flood run of 343 Guilty Spark with swarm
  logging (c10 has no infection checks); in-game soak of a multiworld seed with kill + infection checks; archipelago.gg hosting
  of a custom apworld (unverified); publishing.
- 6.E effects: phase A and B1-B3 are statically verified only; need the game (PLAYTEST "Effects test", "phase B items").
  Not built: Live Grenade, Plasma Pistol Swap, Disarmed, Skull Trap, hud text (QA B1 NO-GO). Weapon-tag merge (sniper into a10,
  `docs/research/spike-sniper-a10.md`; merging is effectively CE-only, `docs/research/weapon-spawn-cross-game.md`) deferred
  until kill checks work in every game.
- 8.H2.7b user session (above); 8.H2.7c turn on H2 locking + checks; 8.H2.8 mission-select UI lock (now part of 8.UI); 8.H2.9c skull checks +
  forcing after runtime items R1-R3 (QA `phase8-h2-9-skulls-qa.md`: forcing off must call skull_set_active(id,0) after 0x38a00;
  both IWHBYD claim paths logged); 8.H2.2 tag definitions wait on the Halo 2 Mod Tools install (user).
  QA 8.H2.6 M1: no H2 seed is generated for play before the launcher handles final_mission "" correctly.
- NEXT after the 2026-12-03 session (user OK): DLL console tee: every DLL console line also written to
  `haloap_dll_<stamp>.log` next to the telemetry, so the user never pastes the console. Build only after MCC is closed; full gate + repackage.
  Same build: item id 1 (`filler`) as a known no-op (no "Unknown item" line), "recieved" typo, the "HALO 3: ODST" label comment
  in `mission_select_logic.h` (real label `HALO 3 ODST`). 8.H3.B3 Halo 3 locking session PASSED 2026-12-03
  (`docs/stage-reports/playtest-2026-12-03-h3-locking.md`); untested: D9 with an unlocked next mission.
- [x] Launcher crash on every MCC exit: fixed 2de2d8c (2026-12-04, `docs/stage-reports/fix-launcher-exit-crash.md`); the Windows
  Application log has no HaloAP_launcher fault since 2026-12-04 01:02 across later sessions (checked 2026-12-09). `docs/stage-reports/playtest-2026-12-04-odst-observe.md` (ODST observe PASSED; audio logs not seen).
- Hide locked missions in the menu, like CE (user 2026-12-03, after the H3 session showed locked Crows Nest listed but refused):
  8.UI ONE shared filter for every game (user 2026-12-03: "the function for all of the games if possible"), replacing the
  CE-only filter and folding in 8.H2.8. Generalise the CE widget path (`mission_select_block.cpp`, `DetourAllocItem`/
  `DetourAddItem`) to a per-game row->mission table keyed by the live game (nav label), fed by each game's lock state.
  R/U first: does each game's list (H2, H3, ODST, Reach) use the same `handleArrayMessage` pattern (1-2 allocs per row) and
  row order; any game that differs gets a documented exception, not a second filter. Session 2026-12-03: the H3, ODST and
  Reach lists all log `Chapter tab setup complete, 0 allocs`, so the CE allocator hook never sees their rows: find each
  game's row builder first. Also retires the CE filter's alloc-count
  heuristic (H3-2 QA m1, Reach's 10 rows). Until then locked missions stay visible and are refused at load.
- Co-op (QUESTIONS #18): shared slot, both launchers connect. Before H2 checks ship: gameplay items apply once (host side), host/guest detection, dedupe of double `complete` / repeat titles / 3-line skull pickup. Logs: `playtest/coop-h2-2026-11-27/`.
- 8.FX cross-game effects framework (ADR-006, user 2026-11-28; replaces the 8.H2.E1-E3 split): E0 research done
  (`docs/research/h2-effects.md`, QA GO-with-fixes) -> F1 framework (table split, dispatch by live game, merge rule,
  completeness test) -> F2 timed skulls -> F3 H2 phase A cells + QA E0 M1-M3 -> F4 user playtest (`/send <slot> <item>`).
- When Halo 2 leaves `HALOAP_EXPERIMENTAL`: bump `required_client_version` and `killsanity_version` (pre-6.G launchers refused).
- ODST (QUESTIONS #14): beacons and audio logs become YAML options.
- Universal Tracker (8cc0416): seeds generated before it track with default kill/skull settings (generate a new seed); not
  tested with the real UT client; QA minors m1-m4 in `phase6-tracker-qa.md`.

## Phase 7 - Release (needs the user's OK to publish)
Package, changelog, setup doc delta; neutral PDB paths are done (`package-release.ps1`). Decide with the user: our own
repo/release, or a PR to spencer2585 (the upstream author asks contributors to coordinate in the AP Discord thread).
Per game after CE: read-only cache reader + golden test -> AI enumeration -> identity decision (ADR) -> runtime hooks;
H2/H3 base support is ours (ADR-004), the order is H2 -> H3 -> ODST -> Reach -> H4.

## Decisions (user)
- 2026-11-21: installs/downloads for the toolchain approved; hold upstream sharing; private GitHub backup; any death counts,
  script kills don't, erases do; Legendary telemetry too; kill checks are player options; Flood excluded for now (QUESTIONS #1-9).
- 2026-11-24: all hostile erases count (#11); `goal_mode` per_game / one_final (#13); Legendary-only H2 skulls are a YAML
  option, off by default, separate per-game skull items (#16). 2026-11-25: Heavy Gravity + Slow Motion retired (#15).
- 2026-11-28: co-op = one shared slot, both launchers connect (#18).
- 2026-11-28: effects framework (ADR-006): game-neutral effect slots (81xxx), a per-game column of implementations, dispatch
  to the live game, a slot only in seeds where every enabled game implements it, held duplicates merge, timed skulls restore
  the player's own skull state, co-op: every player benefits (held in co-op until the co-op check shows how). H2 phase A first.
- 2026-11-28: no more kill-count measuring runs needed. A mission/difficulty with no complete run takes basis
  `kill_ids.scan_basis` = 70% of the hostile enemies the map scan places (max milestone 56%, progression <=35% of the scan);
  every run measured so far (CE Normal 10, CE Legendary 4, H2 Legendary 4: Cairo 115%, Outskirts 92%, Metropolis 102%,
  Arbiter 67%) produced >=59%. CE Legendary provisional = max(Normal proxy, scan); H2 kill checks use it when they ship.
  Measured runs that happen anyway still replace it (Keyes Legendary 543 added).
- Open: at Phase 7, publish as our own fork or contribute upstream?
- Rules for agents: `.claude/skills/halo-ap-orchestrator/SKILL.md`; hard safety rules there and in `CLAUDE.md`.
