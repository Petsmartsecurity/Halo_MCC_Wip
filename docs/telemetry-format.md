# Telemetry log format (Phase 4, Halo CE)

The telemetry mode writes one JSON object per line to `haloap_telemetry_<yyyymmdd-hhmmss>.jsonl` next to the
launcher (one file per launcher run). Telemetry mode never sends checks. Copy the files into `data/h1/telemetry/`
after a playthrough.

Every line has `ev`, `t` (milliseconds since the launcher created the log) and `gen` (see below). Unknown fields are
ignored by the tools, so the format can grow.

| `ev` | When | Fields |
|---|---|---|
| `session` | once, first line of the file | `build` (MCC `build_tag.txt` first word; empty if the launcher was not given it), `launcher` (`haloap::kVersion`). `gen` is 0. |
| `mission_load` | a CE mission loads (MISSION_LOAD) | `mission` (e.g. `a10`), `difficulty` (PLAN 5.5: `easy`/`normal`/`heroic`/`legendary`, or the raw number for any other value; left out when unreadable, and in logs written before 5.5, which are Normal runs). Increments `gen`. |
| `pipe` | the DLL pipe state changes | `state`: `connected` (emitted when the DLL's HELLO arrives; a second HELLO logs `disconnected` then `connected`) or `disconnected` (emitted when the launcher shuts down; there is no earlier detection hook yet). |
| `death` | actor_died, not inside actor_erase | see below |
| `erase` | actor_died inside actor_erase | same fields as `death` |
| `squad` | right after each death/erase: that squad's counters | `mission`, `enc`, `sq`, `living`, `spawned` |
| `mission_end` | MISSION_COMPLETE | `mission`, `reason` (`won` only; quits are not reported), `rejected` |
| `swarm` | a DLL message starting `SWARM: ` (a Flood infection form died; PLAN 5.7, log-only) | see below. Does not change `gen`; no `squad` line. |
| `h2` | a DLL message starting `H2: ` (Halo 2 observe-only build, ADR-004 decision 5) | `msg`: the text after the prefix. Does not change `gen`; has no `mission` field. When the text carries ` diff=<n>` the line also gets the same `difficulty` field as `mission_load`. |
| `h3` | a DLL message starting `H3: ` (Halo 3 observe-only build, PLAN 8.H3.2) | `msg`: the text after the prefix; same rules as `h2` (no `gen` change, no `mission` field, `difficulty` from a ` diff=<n>` token). |
| `odst` | a DLL message starting `ODST: ` (Halo 3: ODST observe-only build, PLAN 8.ODST.O) | `msg`: the text after the prefix; same rules as `h2` / `h3` (no `gen` change, no `mission` field, `difficulty` from a ` diff=<n>` token). |
| `reach` | a DLL message starting `REACH: ` (Halo: Reach observe-only build, PLAN 8.REACH.O) | `msg`: the text after the prefix; same rules as `h2` / `h3` (no `gen` change, no `mission` field, no `difficulty` field: Reach lines carry `diffO` / `diffG`, never a ` diff=` token, because the order is unproven). |
| `effect` | DLL `EFFECT_APPLIED:` / `EFFECT_SKIPPED:` (ADR-005) | `mission`, `item` (AP item id), `index` (AP item index), `result` (`applied` or `skipped`). Does not change `gen`. |
| `deathlink` | DeathLink (ADR-008): a send (DLL `DEATH:`) or a receive (Bounce, DLL `DEATHLINK_DONE:`) | `dir` (`send` / `recv`), `result` (send: `sent` / `held` / `dropped` / `unavailable`; recv: `forwarded` / `dropped` / `unavailable` / `posted` / `applied` / `not_observed`), `reason` (why for `dropped` / `unavailable`: `off`, `offline`, `cooldown`, `own_echo`, `no_game`, `not_in_mission`, `ttl`, `died`, ...; empty otherwise), `game` (`ce` / `h2` / `h3` / `odst` / `reach` (DL5a; the launcher parses all five, the games' send paths arrive with DL5b-d): the game of the death on a send line, the game a DLL reported with `DEATHLINK_CAPS game=` on an `unavailable` line; empty on `recv` lines other than `unavailable`, the launcher does not know which game receives), `mission`, `source` (the player's slot name: ours for a send, the dying player's for a recv), `ekf` and `tick` (send only: unit kill flags as a number, game tick; CE: `0x20`/`0x40` as read from the object, every other game: normalised to `0x20` = the game's scripted `unit_kill` bit, `0x00` = not, `0xFF` = unreadable, so one rule serves all games), `amnesty` and `amnesty_of` (send only, only when the seed's `death_link_amnesty` is above 1: the death count "n of N"; a death below N is `result` `held`, `reason` `amnesty`). Does not change `gen`. |

## `gen`

Integer, 0 before the first mission load, incremented on every `mission_load`. A checkpoint revert does NOT change
it. Actor handles (`ah`) are only comparable within one `gen` of one file.

## DeathLink pipe lines, all games (DL5a)

DLL -> launcher `DEATH: game=<ce|h2|h3|odst|reach> unit=0x<hex> ekf=0x<hex> tick=<uint>` (all four keys once, any order; the game token is the one new thing in DL5a) and `DEATHLINK_CAPS: send=<0|1> recv=<0|1> why=<token>[ game=<ce|h2|h3|odst|reach>]` (any key order; the 3-key form of DL1-DL4 stays valid and reads as "this game"). The DLL sends one `DEATHLINK_CAPS` per game it can report on (CE today: `game=ce`), again after a pipe reconnect; the launcher keeps the newest per game, clears them when a DLL (re)starts (`HELLO`), and prints `[ap] DeathLink send unavailable in Halo 3 (<why>): your deaths will not be sent` (and the `receive` twin) only for the game that failed, with a telemetry `deathlink` line `result:"unavailable"` and that game. `launcher -> DLL DEATHLINK: <seq>` and `DEATHLINK_DONE: <seq> <result>[ <reason>]` are unchanged; `DEATHLINK_DONE` reasons gain `game_changed` (the kill was received in another game or a menu than the one live now) and `mission_changed` (a mission load or restart happened after receipt): a kill is never applied in a later mission or game. One amnesty counter and one 3 s cooldown serve every game (keyed by seed + slot). The Bounce cause text names the game: `<slot> died in <mission> (Halo CE|Halo 2|Halo 3|Halo 3: ODST|Halo: Reach)`.

## `death` / `erase` fields

| Field | Meaning |
|---|---|
| `mission` | mission code from the last valid MISSION_LOAD; `""` if none (cleared on MISSION_COMPLETE or an unparseable load) |
| `enc`, `sq`, `pl` | encounter, squad, platoon index of the actor; -1 = none/unreadable |
| `variant` | tag index of the actor variant (`var & 0xFFFF`) |
| `var_handle` | full variant tag handle, hex string |
| `swarm` | actor flag bit 0. Always false in practice: swarm deaths take another path (0xc044c8); they are logged as `swarm` lines instead (below). |
| `ah` | actor handle, hex string (`0xffffffff` if unreadable) |
| `unit` | the actor's unit object handle (+0x10), hex string |
| `ekf` | unit kill flags, `obj+0xF6 & 0x60`, hex string: `0x20` = scripted `unit_kill`, `0x40` = silent kill, `0x00` = normal death (or unreadable) |
| `el`, `et` | encounter living / total after the death; -1 = unreadable. `el == 0 and et > 0` means the encounter was cleared. |
| `tid` | OS thread id of the game thread that ran the hook |

`squad` line: `living` is the squad's living count after the death; `spawned` is the squad total at that moment
(alive + dead + erased), NOT a count of actors ever spawned. -1 = unreadable.

## `rejected`

On `mission_end`: number of KILL/ERASE pipe messages the launcher failed to parse since the last `mission_load`.
Non-zero means events were lost (the DLL and launcher formats may have drifted; the DLL format string lives in
`mcc-ap/HaloAP_Shared/shared/ai_event_format.h`).

## Known gaps

- Swarm deaths are logged only as `swarm` lines (PLAN 5.7); they are not `death` lines and are not counted by anything. Co-op client deaths (0xb04990) are not hooked.
- Events sent while the pipe is down never reach the launcher; `tools/h1/reachability.py` marks a mission `untested`
  if a `pipe` `disconnected` falls between its `mission_load` and `mission_end`.

## Squad fields reflect the squad at death time

`enc`, `sq`, `pl` (and the `squad` lines, `el`/`et`) describe the squad the actor is in WHEN IT DIES. CE scripts
migrate actors (`ai_migrate`) into other squads, often empty destination squads with 0 starting locations, and some
actors report enc/sq = -1. So per-squad and per-encounter `seen`/`partial` in `reachability.json` can be attributed to
the destination squad, and squad/encounter checks need origin tracking (spawn squad per actor handle) later. Kill
COUNTS do not depend on squads: they are by actor `variant` (ADR-003 amendment 2); `reachability.json` has
`_counted_kills` per mission by that rule.

## `h2` lines (observe-only)

The launcher writes the text of every `H2: <text>` pipe message as `{"ev":"h2","t":..,"gen":..,"msg":"<text>"}` and does
nothing else with it: no mission state, kill tracker, location or goal. `msg` is JSON-escaped (control characters become
`\u00XX`), cut to 2048 bytes at a character boundary, and invalid UTF-8 bytes become U+FFFD. `tools/h1/reachability.py`
ignores `h2` lines (tests/test_reachability.py). The format of `<text>` belongs to the DLL. Skull lines (PLAN 8.H2.9b): `ev=skull ... path=claim|notify_script|notify_event n=<engine skull id> [plr=..] src=<ret rva> code=<mission> diff=<difficulty>`
(`claim` = `skull_claim`, `notify_*` = the host unlock call from the script path or from the IWHBYD event handler) and
`ev=skull_apply ... mask=<MCC mask hex> pre=<active engine-id mask before> act=<after> mode=.. diff=.. code=..` (`-` = unreadable).
`python -I tools/h2/summarize_telemetry.py <jsonl>` folds them.

## `h3` lines (observe-only)

Same pipe/launcher handling as `h2` (`H3: <text>` -> `{"ev":"h3",...,"msg":"<text>"}`, nothing else happens). The text is `ev=<name> n=<seq> tid=<thread> k=v ...`:
`install` (on/off hooks, anchor flags), `attach`/`unload`/`replaced`/`reattach`/`hookdrop`, `change` (every load / quit-to-menu request: `src=queue|checkpoint|menu|other`, `quit=1`
for a NULL or mode-3 request, `mode camp map diff path`), `start` (`kind=load|reset|other ok mode camp map diff zs ins gdiff gmode scn=<campaign>/<map> path`; `diff` = the
load being started, `gdiff` = the game globals after the start), `revert`, `restart`, `won` (`first`, `was` = the engine's level-won byte before the call), `title` (`idx dur`),
`shell` (`msg`, coalesced), `died` (`kind=kill|script|unknown`, `ah unit sq ch sub st`, `salt=bad` when the actor array layout check fails) and `erase`
(`actor_delete` with died=0, thinned after 400 per start; `cnt`). `map` = MCC legacy map id (data/halo3/missions.json), `ch` = character tag handle (low 16 bits = tag index in data/halo3/actors.json).
`python -I tools/h3/summarize_telemetry.py <jsonl> ...` folds them.

Lock fields (8.H3.B2, ADR-007): on a campaign `change` line `lock=allow|null|quit why=<reason> n=<mission n>` (`null` = the load was refused with the engine's
own return to the menu, `quit` = the load was let through and quits after it; reasons `unlocked locked unreported cutscene seedoff afterwin quit notcampaign
unknownmap badopts`); `sup=1` on a `start` / `title` of a locked load (no check left for it); `won` carries `sent=0|1` for a pool mission; `lock_quit`
(`via=tick|shell ok`) is the injected quit sequence; `install` has `late=1 map lock` when the module attached after a mission had loaded. The checks
themselves (`MISSION_LOAD:`, `MISSION_COMPLETE:`, `CHAPTER:`) are launcher messages, not telemetry lines.

## `odst` lines (observe-only)

Same pipe/launcher handling as `h3` (`ODST: <text>` -> `{"ev":"odst",...,"msg":"<text>"}`, nothing else happens: no check, lock, goal). The text is `ev=<name> n=<seq> tid=<thread> k=v ...`
(source `hooks/odst_observe.cpp`, evidence `docs/research/odst-base-hooks.md`). Events as for `h3` (`install`, `attach`/`unload`/`replaced`/`reattach`/`hookdrop`, `change`, `start`, `revert`, `restart`,
`won`, `title`, `shell`, `died`, `erase`) with the ODST deltas: `map` = the options map id (4100..6150, `data/odst/missions.json` `legacy_id`); **every `start` / `change` / `won` / `level_advance` line carries
`surv=`** (the survival flag G[0x173]; `start` also `osurv` = options +0x163, `change` takes it from the options): `surv=1` is Firefight (mode 1 on the campaign maps), never a campaign event; `died` / `erase` carry
`ch` (actor +0x58, layout R) and `raw=` (eight dwords at actor +0x54..+0x70); `install` has `gpset=` (the script-set link) next to the H3 anchor flags.
ODST-only events: `level_advance` (**the mission completion**: `id` = the next level id hex, `map`, `surv`, `n` = calls since the load began, `once=1` for the first call of a campaign load, `hub=1` = id 0x4f4 inside h100
= Mombasa Streets Complete, `prep` = G[0xFA70]), `won` (only the Epilogue and Firefight are expected: `first was mode surv prep map fn`), `gpstore` (right after each `start`: `nz` non-zero dwords of the store that arrives
with the options and `w=idx:hex,...`, at most 12), `gp` (a `gp_bit_set` with value != 0: `id val src=script|other ret map`; script sets always, other callers the first 8 per load then every 32nd with `cnt`; id 0x6a2 =
`gp_h100_from_mainmenu` is always logged), `beacon` (`id` 0x4ed..0x4f2 = sc100..sc150, `known`), `audio` (`raw` short), `segment` (`name`, <= 40 chars).
`python -I tools/odst/summarize_telemetry.py <jsonl> ...` folds them (it reuses the line grammar of the H3 summariser).

## `reach` lines (observe-only)

Same pipe/launcher handling as `h3` / `odst` (`REACH: <text>` -> `{"ev":"reach",...,"msg":"<text>"}`, nothing else happens: no check, lock, goal). The text is `ev=<name> n=<seq> tid=<thread> k=v ...`
(source `hooks/reach_observe.cpp`, evidence `docs/research/reach-base-hooks.md`). Events as for `odst` (`install`, `attach`/`unload`/`replaced`/`reattach`/`hookdrop`, `change`, `start`, `revert`, `restart`, `shell`, `died`, `erase`, `segment`)
with the Reach deltas. Game-thread lines carry `gtype` (`*(int*)(G+0x14e8)`, 3 = campaign), `mode` (G[0x10]), `g11`, `gmap` (options map id, G+0x50) and `scn=<camp>/<map>` (scenario tag); `map` = the options map id (5005..5080 for the 12 campaign maps, `data/reach/missions.json`
`legacy_map_id`; Firefight maps are 7000+, a separate gate). There is no `diff=` token on purpose: `diffO` (options +0x1D4) and `diffG` (G[0x1e4]) are raw, the order is R, so the file gets no `difficulty` field. `start` also has `zs` and `rawA` / `rawB` (raw option dwords).
`change` has `src=queue|checkpoint|menu|other`, `null=1 quit=1` for a NULL request, `quit=1` for mode 4. `revert` has `ret` (33b51 = pump, 35587 = game-end handler) and `flags`; `restart` has `ret`; a failed revert shows `revert` -> `restart` -> `start kind=reset` together.
Reach-only events: `won` (the `game_won` script evaluate 0x1b0810 since 2026-12-06, was the impl 0x59330: `first`, `was`/`lost` = the won / lost bytes before the call, `src=script` (every call of the hooked evaluate; `other` only if the evaluate -> impl link was not verified at attach; `forced|net|packet|ending` appear only in sessions recorded before 2026-12-06), `counts=1` = first call on a campaign run, `ret`,
`after`/`lostA`/`time` = the bytes and the win time `G[0x1eabc]` read after the call (0 = a win time never stored; old forced ends), `n` calls this load, `mapgate` (map id in the 12-id set on both options and scenario), `gtype3`, `mode1`, `rep` on repeats; `install` has `wonscript=`);
`title` (every chapter-title evaluate: `pre`/`post` = the store before/after, `changed`, `chapter=1` when it changed to a non-zero id and is new for this (load, map, sid), `gate=1` when the campaign gate (map-id set, `gtype` 3, mode 1) holds, as `mapgate`/`gtype3`/`mode1` on `won`, `n`, `fn`, `arg`); `died` / `erase` carry `fl` (actor +6) and `raw=` (eight dwords at actor +0x54..+0x70, the character field is R).
`python -I tools/reach/summarize_telemetry.py <jsonl> ...` folds them (Firefight kept in its own block).

## `swarm` lines (log-only, PLAN 5.7)

One line per Flood infection form (swarm member) death, from a DLL message `SWARM: ah=.. unit=.. enc=.. sq=.. var=.. ekf=..
members=.. tid=..` (format: `ai_event_format.h`). The launcher writes
`{"ev":"swarm","t":..,"gen":..,"mission":"..","enc":..,"sq":..,"variant":..,"var_handle":"0x..","ah":"0x..","unit":"0x..","ekf":"0x..","members":..,"tid":..}`
and does nothing else with it: no `squad` line, no KillTracker, location or goal. A malformed line counts in `rejected`.

| Field | Meaning |
|---|---|
| `enc`, `sq` | encounter / squad of the SWARM actor (death-time, like `death`); -1 = none/unreadable |
| `variant`, `var_handle` | the swarm actor's variant tag (`var & 0xFFFF`) / full handle |
| `ah` | the swarm actor handle, shared by every member of that swarm (not unique per death) |
| `unit` | the dying unit's object handle: unique per infection form, the dedupe key |
| `ekf` | unit kill flags (`obj+0xF6 & 0x60`), as for `death` |
| `members` | the swarm actor's member count BEFORE this death (`actor+0x14`); the last member sees 1 (R: plausibility only) |
| `tid` | game thread id |

`tools/h1/reachability.py` ignores `swarm` lines in `fold()` (a swarm line never makes a mission "seen" or cancels a pipe drop) and
folds them separately into `_swarm_kills`: `{mission: {runs, max, total, by_variant}}` with unique unit handles per run
(one `mission_load` of one file); `by_variant` is the largest per-run count per variant tag index.
