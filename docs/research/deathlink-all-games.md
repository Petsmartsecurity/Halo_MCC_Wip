# DeathLink in every supported Halo (DL5 research: Halo 2, Halo 3, ODST, Reach)

Status: research only, 2026-12-06. Nothing built. Request (user 2026-12-06): DeathLink (send and receive), shipped and playtested in Halo CE (DL1) with amnesty (DL4), must work in
every game the fork supports, as ONE system (the launcher's policy and the amnesty counter are game-agnostic and keep counting across games).
Builds on `docs/decisions/ADR-008-deathlink.md` (+ DL4 addendum, + the DL5 addendum drafted at its end), `docs/research/deathlink.md` (CE design, R1-R7),
`docs/research/{h2,h3,odst,reach}-base-hooks.md`, `docs/research/h2-effects.md`, `docs/research/h2-kill-path.md`, `docs/stage-reports/{reach-crash-audit,fix-reach-won-hook}.md`.
Tags: **V** = read in disassembly/decompile or script-table bytes of the INSTALLED DLLs (build in `data/build_fingerprint.json`), **H** = inferred, **R** = needs a runtime
check (numbered in section 8). Evidence method: read-only Ghidra headless against `re-projects/{halo2,halo3,odst,reach}` (`tools/shared/ghidra_query.ps1`, plus two scratch
scripts for disassembly / operand search), read-only Python over the DLL bytes (`tools/h2/check_effect_commands.Image`, `tools/shared/sigscan.py`), and
`tools/shared/check_hook_callers.py` with the four new targets as `--extra`. No game process, no write to the MCC install, no source change.

## 0. Recommendation in one page
1. **Send (all four games): one new detour per game on `unit_die`** (H2 0x8f6a90, H3 0x354f70, ODST 0x399750, Reach 0x489aac). The player never reaches `actor_died`
   (V: `unit_die` calls it only `if (unit + actorField != -1)`; the player unit has no actor), so the existing `actor_died` hooks cannot see it. `unit_die` is already a
   signed anchor in each observer (`kUnitDiePattern`), so "new hook" means moving an existing anchor into the hook table. **check_hook_callers.py result for all four: PASS,
   2 direct call sites each, 0 FAIL, 0 WARN** (section 7). The detour runs on the game thread, reads the players datum array, and compares the dying handle with player 0's unit.
2. **Receive: the same self-checking HaloScript line as CE, posted through each game's string channel.** H2: the existing `H2PostHaloScript` path. H3 / ODST / Reach: a new
   shared **gen3 post channel** = call the engine object's vtable slot 9 (a lock-free string push, V byte-identical in H3 and ODST, same job in Reach) with `"HS: <line>"`. **No
   game-thread hook and no game memory write are needed** (rejected: calling `unit_kill` natively from a per-tick hook; no such tick hook exists and the arrays are TLS).
   Every name of the line exists and is a real (non-stub) function in all four script tables (section 2). The line also tests `(game_is_cooperative)`, so co-op is held in-line
   in all four games.
3. **Gating:** reuse each observer's load / won / quit signals to build one "live mission" state per game (the H2 pattern: `EffectsSetH2InMission` at load, complete, shell quit).
   H2 gets the CE-style guarded cinematic-byte read (V found: global pointer RVA 0x15f4928, byte +10). **Gen3 has no worker-readable cutscene signal** (TLS) and no HS query
   (`cinematic_in_progress` exists in Reach's table but is the shared no-op stub: V), so gen3 cutscene gating is an R-check first (R-G3-5), with optional hooks (DL5e) only if needed.
4. **Cross-game: no policy change.** `DeathlinkPolicy` and `AmnestyCounter` take no game argument; the count is keyed by seed + slot. What must change: `ParseDeathReport` accepts only
   `ce|h2|h3` (add `odst`, `reach`), `DeathCause` names, `DEATHLINK_CAPS` needs a `game=` key (today one global caps state), and the DLL's `LiveGame` enum / a game epoch for the pending kill.
5. **Version:** a seed with `death_link` on AND any non-CE game enabled should require launcher **1.2.13** (the first build with non-CE DeathLink); CE-only seeds keep 1.2.11 / 1.2.12.

## 1. What is shared (V unless stated)
### 1.1 Launcher and pipe (what DL5 must and must not touch)
| Item | Finding | File |
|---|---|---|
| Send policy | `DeathlinkPolicy::OnDeathReport(optionOn, slotConnected, now)`: no game parameter. Order: option off, offline, 3 s cooldown, then amnesty. | `deathlink_policy.h` |
| Amnesty counter | `AmnestyCounter` bound by seed + slot on slot connect, file `haloap_amnesty_<hash>.txt`, never keyed by game. A CE death, an H2 death and an ODST death advance the same count. | `deathlink_amnesty.*`, ADR-008 DL4 |
| `DEATH:` parse | `ParseDeathReport` rejects any `game=` other than `ce`, `h2`, `h3` (`pipe_protocol.cpp:267`): **ODST / Reach reports would be dropped as malformed**. Fix: accept `odst`, `reach`. | `pipe_protocol.cpp` |
| Cause text | `DeathCause`: `h2`->"Halo 2", `h3`->"Halo 3", else "Halo CE": add "Halo 3: ODST", "Halo: Reach" (an unknown token must not print "Halo CE"). | `deathlink_policy.cpp:60` |
| Mission in the cause / telemetry | `m_mission` is set from `MISSION_LOAD` for every game that sends it (H3, ODST, Reach observers do). A death between missions has an empty mission: cause is "<slot> died (Halo X)". | `ap_bridge.cpp` |
| Caps | `DEATHLINK_CAPS: send= recv= why=` has no game field; the launcher keeps ONE state and prints "unavailable in this game". With five games the DLL must say which game: add `game=<token>` (parser accepts 3 or 4 keys; per-game state in the bridge). | `pipe_protocol.cpp:311`, `ap_bridge.cpp:177` |
| Receive path | `OnBounced` -> `DEATHLINK: <seq>` over the one pipe (one pipe per MCC process). The launcher does not know which game is live and does not need to. | `ap_bridge.cpp:134` |
| Cooldowns | launcher 3 s between any DeathLink events (all games); DLL 5 s after a post or a player death. Both are cross-game by construction. | |

### 1.2 DLL state machine (what must be generalised)
- `dl::State::Poll` already drops a pending kill with `not_in_mission` when the live game goes `None` (CE teardown / menu), and with `game` for `LiveGame::Other` (today = H2).
  DL5 turns `Other` into "a live game whose receive channel is not usable" and adds `H2, H3, Odst, Reach` to `LiveGame`.
- **Gap (cross-game, new):** a kill is pending (up to 10 s) when the player moves CE -> H2 (or restarts). `Poll` only sees `None` if a 100 ms tick lands in the gap between the
  two missions' live flags; the settle gate (8 s after the new load) then lets a kill received BEFORE the load fire INTO the new mission when 8 s < TTL 10 s. Fix (T1, pure logic,
  unit-tested): `OnReceive` records the live game id and a mission epoch (the counter `OnMissionLoad` bumps); `Poll` drops with `game_changed` / `mission_changed` when either differs.
- Echo token (`EchoToken::Consume(now, ekf)`) consumes only a death with the scripted-kill bit `ekf & 0x20`. **Normalise per game**: the gen3/H2 detour passes `ekf = (flagWord & scriptMask) ? 0x20 : 0` (raw word logged), so the pure logic, the pipe format and the launcher stay unchanged.
  `scriptMask`: H2 0x20 (CE parity: 0x40 deaths are sent and logged), H3 / ODST 0x40 (`unit_kill`; 0x80 = `unit_kill_silent` H), Reach 0x20 (`unit_kill` sets 0x20; the silent form adds 0x40).
  This guard is the one that prevents a cross-machine ping-pong (our kill's death reported as a real death), so **R-x-2 (flag still set at `unit_die` for a scripted kill) is mandatory in every game** before friends get it; fallback if a game clears it first: consume ANY player death within 1.5 s of our post.
- `DeathLinkTick(pipe, now, ceLive, otherLive, invulnerable, coopHold)` is called from `EffectsTick` under the effects lock; gen3 games must report live through a new
  `DeathLinkSetLive(game, bool)` (not through `fx::Game`: the effect queue stays CE/H2-only and must keep seeing `gate.game = None` in gen3).

### 1.3 The kill line (V in all four tables)
CE keeps its shipped line. H2 / H3 / ODST / Reach use the same text plus the co-op test:
`(if (and (not (game_is_cooperative)) (> (unit_get_health (unit (list_get (players) 0))) 0)) (unit_kill (unit (list_get (players) 0))))` (134 chars, limit 0x400).
Script-table facts (name entry RVA -> evaluate RVA; all `stub=False`, flags 0 unless noted; types are the game's own ids):
| Name | H2 | H3 | ODST | Reach |
|---|---|---|---|---|
| `unit_kill` (void,[unit]) | ev 0x784fe0 | ev 0x1e4d94 | ev 0x217b58 | ev 0x19dd8c |
| `unit_get_health` (real,[unit]) | ev 0x785a50 | ev 0x1e3364 (shared with `object_get_health`) | ev 0x215b84 | ev 0x19b014 |
| `players` () -> object_list | ev 0x78bd70 | ev 0x1e218c | ev 0x214990 | ev 0x199634 |
| `list_get` (object_list,short)->object | ev 0x78bf60 | ev 0x1e2720 | ev 0x214f40 | ev 0x199e44 |
| `unit` cast (flags 2) / `if` / `and` / `>` (flags 2) | present | present | present | present |
| `not` (bool,[bool]) / `game_is_cooperative` () bool | ev 0x78bce0 / 0x789a20 | 0x1e1e8c / 0x1f2fd4 | 0x214690 / 0x2269b0 | 0x1992b4 / 0x1b08d4 |
Health semantics (V): H2 `0x93f990`: object null -> `DAT_180c32c5c` = **-1.0f** (bytes `00 00 80 bf`), dead bit (`+0x10a` bit 2) -> 0, else `float +0xec`. H3 `0x1e3364`: null -> `DAT_180847698`, dead bit (`+0x110` bit 2) -> 0, else `+0xf4`.
ODST `0x215b84`: dead bit `+0x104` bit 2, health `+0xe8`. Reach `0x19b014`: dead bit `+0x138` bit 2, health `0x49dbec(handle)`. So `(> health 0)` is false for "no unit" and "already dead" (the self-check holds without a worker read).
`unit_kill` effect (V): H2 `0x8faf30`: `obj+0x10a |= 0x20` + `0x8dc760` (mark for update); H3 `0x34d520`: `hdr+0x110 |= 0x40` + `0x340c58`; ODST `0x3918c8`: `+0x104 |= 0x40` + `0x37c050`; Reach `0x47caa8(unit,0,1,2,0)`: `+0x138 |= 0x20` (0x60 if silent) | 0x800000, + mark `0x46c854`. The death itself then arrives later through `unit_die` (H, same as CE).
Gate work: `tools/h1/check_effect_commands.py::check_deathlink` and the H2 twin must grow `and` / `not` / `game_is_cooperative` and run for 4 more tables (new gate `deathlink-commands` covers all five games).

### 1.4 How a gen3 `HS:` line reaches the game (V)
Engine object vtable slot 3 is the shell push the observers already hook; **slot 9 is the string push**: `(engine, const char*)`: pop a node from the free SList (engine+0x440; Reach +0xC40), set message id -1 and the string flag, `_strdup` (Reach: `_aligned_malloc` + memcpy; empty string ignored), push on the work SList (+0x430; Reach +0xC30). Lock-free, same as CE slot 9 and H2 `shell_string_cmd`.
| Game | vtable (RVA) | slot 9 fn | pump ("MPBOT: " then "HS: " strncmp) | engine object |
|---|---|---|---|---|
| H3 | 0x761b40 (slot 3 = 0xb3e8) | **0xbf68** | 0xb468 -> console evaluator `0x102a08` then `0x104acc`, run `0x10198c` | `g_engine` already stored by `DetourShell` |
| ODST | 0x7b5c50 (slot 3 = 0xb9f8) | **0xc61c** (byte-identical to H3's) | 0xba78 -> `0x120b90` / `0x122ddc` / `0x11fae8` | NOT stored today (one `store` in `DetourShell`) |
| Reach | 0x985e70 (slot 3 = 0xf1bc) | **0x10008** | 0xf26c; skips with a console message "global scenario handle is no longer valid" when no scenario (so a post in a menu is harmless) | NOT stored today |
Anchor signatures (no hook, so no `check_hook_callers`; unique, `sigscan.py`): H3 0xbf68 and ODST 0xc61c: `48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 20 48 8B F9 48 8B F2 48 81 C1 40 04 00 00 FF 15 ? ? ? ? 48 8B D8 48 85 C0 74 ? 83 48 08 FF 48 8B CE C6 40 0C 01 FF 15 ? ? ? ? 48 8D 8F 30 04 00 00 48 8B D3 48 89 43 10`;
Reach 0x10008: `48 85 D2 0F 84 ? ? ? ? 48 8B C4 48 89 58 08 48 89 68 10 48 89 70 18 48 89 78 20 41 56 48 83 EC 20 80 3A 00 48 8B EA 4C 8B F1 74 ? 48 81 C1 40 0C 00 00 FF 15 ? ? ? ? 48 8B F0`.
Post = read `vtable[9]` from the captured engine, require it to equal `module base + anchor RVA` (fail closed otherwise), pin the module (`obs::Pin`, H2 pattern), call under the effects lock. Gen3 slot 9 is NOT hooked (CE hooks it), so `vtable[9]` is the original function and nothing can recurse.
R-G3-3: the first gen3 `HS:` post ever made by this fork (run `(if (and (not (game_is_cooperative)) ...)` and confirm the player dies, no console error, no compile failure).

## 2. Halo 2 (DL5b)
**Send anchor (V):** `unit_die` 0x8f6a90 `(uint unit, int dmg_type, vec* v, byte, char)`; callers only 0x8f5bf0 (damage: killing blow) and 0x8fb760 (death event, passes -1; reached from 0x91ac10 / 0x92a500 = the sim-event handlers, so it is also the guest-side path, not "script only": the H claim in `deathlink.md` 2.2 that `dmg_type == -1` means script is **withdrawn**; log it, never rule on it). It is the 11th H2 hook (10 now; cap 16; `kHookCount = P_UNIT_DIE + 1`, the pattern already sits right after the hooks). Detour = pre-hook, forwards all 5 args, calls the original once.
**Player unit (V):** players datum array global RVA **0xe80a28** (`DAT_180e80a28`); anchor = the `48 8B 0D rel32` at +0xF of `0x7b8170` (the `players` list builder), signature (unique): `48 89 5C 24 08 57 48 83 EC 20 E8 ? ? ? ? 48 8B 0D ? ? ? ? BA FF FF FF FF 8B F8 E8 ? ? ? ? 8B D8 83 F8 FF 74 ? 0F 1F 80 00 00 00 00 48 8B 0D ? ? ? ? 48 8B 51 48 48 85 D2 74 ? 4C 8D 04 0A EB ? 45 33 C0 0F B7 D3`.
Element base = `arr + [arr+0x48]` (offset form, 0 = none), stride **0x224**, unit handle at **+0x2c** (-1 = no unit). `players` = every valid element whose +0x2c != -1, in index order; `(list_get (players) 0)` = the first such. DL player = element 0..3's first with a unit; dying `unit == that`.
**Scripted flag:** object body = the game's own `0x8d7000(header)` (called from `unit_die+0x57`; object table global = `unit_die+0x2B` RIP load, RVA 0x18b7398, header = base+idx*0xc), flag word `+0x10a`, `scriptMask 0x20`. The detour calls `0x8d7000` itself (anchor: the `E8` at unit_die+0x57, checked like `kUnitDieCallOffset`); SEH-guarded. H (R-H2-2).
**Receive:** the shipped H2 channel: `H2PostHaloScript` (shell_string_cmd anchor, 32-node free list, `H2CanPost()` + 2-post budget; DeathLink counts as one post of the tick). The line of 1.3. `DeathLinkTick` gets `H2` live + `H2CanPost()` instead of `Other`->`game` drop.
**Gating:** live = `EffectsSetH2InMission(true, code)` (V, `h2_observe.cpp:440`: campaign `game_start`), cleared at complete (`DetourComplete`), shell msg 2 / 0xD. Settle 8 s (same clock as the queue). Co-op: `H2CoopHold()` (native G+0x2c8) AND the in-line `game_is_cooperative`; **send is also off in co-op** (the death is real, but a received kill on one lockstep machine desyncs, and co-op's local-player index is unresolved, QUESTIONS #18).
**Cutscene (V found, R to confirm):** `cinematic_start` evaluate 0x7897f0 -> 0x6f5420 sets `*(DAT_1815f4928 + 10) = 1` and `+8 = 1`; `cinematic_stop` 0x789810 -> 0x6f56d0 clears `+10` (V). Same shape as CE's `[cin+10]`: a global pointer + byte, readable from the worker (guarded, module pinned). Anchor: `48 8B 05 rel32` at +0x18 of `0x6f5420`, signature (unique): `40 53 48 83 EC 30 E8 ? ? ? ? 84 C0 74 ? E8 ? ? ? ? 84 C0 74 ? 48 8B 05 ? ? ? ? 48 85 C0 74 ? 80 78 0A 00 74 ? E8 ? ? ? ? B1 01 E8 ? ? ? ? B1 01 E8 ? ? ? ? 33 C9 E8 ? ? ? ?`. Unreadable = hold (receive) / do not send (send), as CE.
**Risks:** (1) the arbiter missions: the player's unit is the Arbiter (same datum, R-H2-6). (2) A death in a cutscene-driven scripted sequence that uses damage, not `unit_kill` (R-H2-4). (3) Lockstep: a kill applied on one machine only (single-player is safe; co-op held). (4) `unit_die` can run twice for a unit through nested calls (riders): the 5 s DLL cooldown and the "first death only" `g_lastDeathMs` rule absorb it.

## 3. Halo 3 (DL5c)
**Send anchor (V):** `unit_die` 0x354f70 `(uint unit, short dmg_type, vec*, ?, char)`; direct callers 0x35433c (damage, passes the damage type) and 0x34cdec (death event, passes 0xffffffff; the revert countdown `G+0xfb74` ends in a revert SECONDS after the death, so the report is made at the death, never at the revert). Signature `48 89 5C 24 10 48 89 6C 24 18 48 89 74 24 20 57 41 54 41 55 41 56 41 57 48 81 EC C0 01 00 00 44 8B 15 ? ? ? ?` is already `kUnitDiePattern` (`h3_observe.cpp:82`, anchor). Hook #10.
**Player unit (V):** players datum = TLS slot **+0x10** (`tls = *(ThreadLocalStoragePointer + _tls_index*8)`; `_tls_index` is already anchored by the observers), data pointer `[arr+0x48]` (absolute), stride **0x2f8**, unit handle at **+0x28** (`players` evaluate 0x1e218c, iterator 0x1308e0). Object: header table `tls[0x38] -> +0x48 -> +0x10 + idx*0x18` = object pointer; flag word `+0x110` (bit 2 dead, 0x40 `unit_kill`, 0x80 silent H), health `+0xf4`.
**Receive:** gen3 channel (1.4): engine object = `g_engine` (set by `DetourShell`), anchor 0xbf68, line of 1.3.
**Gating:** "live" = a successful `DetourStart` with `kind` Load or Reset, mode campaign, map in the H3 table (`FindByMap`); cleared by `DetourChange` with a null / quit option, a first `DetourWon` (deaths after `game_won` are ignored until the next load; also covers the revert that follows), shell 0x2 / 0xD, and a lock-quit (`g_gate.QuitPending()` missions: a locked mission quits to the menu: never live). Settle restarts at every start (a revert goes through `DetourStart` Reset). Cinematics: see 5 (no native signal).
**H3-specific:** cinematic deaths are scripted `unit_kill` (flag) or none; `revert_handler` also runs for the cutscene-skip `game_revert` and the win path: reverts are never deaths and the detour is on `unit_die`, not on the revert. Armor-lock / equipment do not change the line.

## 4. Halo 3: ODST (DL5c, same step as H3: the code is shape-identical)
**Send anchor (V):** `unit_die` 0x399750 `(uint unit, ?, char)`; direct callers 0x3989d0 / 0x39111c (the two `E8` sites the gate found: 0x3993eb and 0x391216 inside them). `kUnitDiePattern` exists (`odst_observe.cpp:98`). Hook #15 of 16 (**one slot left**; DL5e's 2 cinematic hooks would need `kMaxHooks` raised).
**Player unit (V):** players TLS **+0x10**, `[arr+0x48]`, stride **0x418**, unit **+0x28** (evaluate 0x214990, iterator 0x1426a4). Objects `tls[0x20] -> +0x48 -> +0x10 + idx*0x18`; flags `+0x104` (0x40 kill), health `+0xe8`.
**Receive / gating:** as H3 (anchor 0xc61c; `g_engine` must be stored in `DetourShell`, ODST `DetourShell` line 548). Live from the ODST `DetourStart`, same clears.
**Hub (ODST-specific):** the hub `h100` (Mombasa Streets) is an ordinary campaign map in the observer; the player there is the Rookie, in the flashbacks an ODST squad member: **the same player datum 0**, so one rule covers both (R-G3-6). Hub deaths are real deaths (revert to the last checkpoint / safehouse state) and are sent by default (QUESTIONS #32 b). Firefight (mode != campaign) is never live. A death inside the hub's scripted transitions is a `unit_kill` (flag) and not sent.

## 5. Halo: Reach (DL5d)
**Send anchor (V):** `unit_die` 0x489aac `(uint unit, byte, char)`; direct callers at 0x47d855 and 0x4886f3 plus a vtable reference (0x4e7e744: indirect, fine). `kUnitDiePattern` exists (`reach_observe.cpp:71`). Hook #11 of 16. Large function (1317 bytes), standard prologue `48 89 5C ? ? 55 56 57 41 54 41 55 41 56 41 57 48 81 EC 80 00 00 00 ...`: MinHook-safe; the checker's lesson (small impl with live volatile registers) does not apply and the result below confirms it.
**Player unit (V):** players TLS **+0x18**, data pointer `[arr+0x50]`, stride **0x490**, unit **+0x28** (evaluate 0x199634, iterator 0x13870). Objects: `tls[0x10] -> +0x50 -> +0x10 + idx*0x18` (the same expression `unit_die` itself uses); flags `+0x138` (0x20 = kill request, 0x40 = silent, bit 2 dead, 0x800000 set by `unit_kill`).
**Receive / gating:** gen3 channel (anchor 0x10008; engine +0xC30/+0xC40 lists; `g_engine` to be stored in `DetourShell` line 524). Reach's pump refuses an `HS:` line without a valid scenario handle (harmless in menus). Live from the Reach `DetourStart`; `game_won` hook = the script evaluate 0x1b0810 (a first `src=script` win clears live); `m70_a` (credits) and the Noble Actual cutscene map never go live (no player combat).
**Reach-specific (Lone Wolf, `m70_bonus`):** the mission is an endless hold-out, deaths are the normal outcome, and its end is a scripted death. Rules: normal deaths send; the scripted end (a `unit_kill` -> flag 0x20, and/or after the won/credits transition) never sends (R-G3-7 logs the full flag word and the `won` state at every `m70_bonus` player death). Default question to the user: QUESTIONS #32 c.
**`cinematic_in_progress`:** present in Reach's script table but its evaluate 0x86cbc is the shared no-op stub (`mov ecx,edx; xor edx,edx; jmp 0x85de0`): no HS cutscene query exists in any game (V, all four tables; the same name is absent in H2/H3/ODST).

## 6. Cutscene gating, gen3 (the one open design item)
- H2: solved natively (section 2). CE: shipped.
- Gen3: `cinematic_start` writes into TLS-resident structures (H3 evaluate 0x1f1d60: `tls[0x40]+4`, `tls[0xb0]+0x248`, `tls[0x30]+0x20`, `tls[0xa8]+5/0x2f`, ... which of them is "the" flag is U), so a worker-thread read is impossible (no game TLS off the game thread).
- Options: (a) accept: a kill that lands in a cutscene is a scripted-sequence death at worst (a revert, like any death); R-G3-5 measures it. (b) DL5e: hook the two HS-table entries `cinematic_start` / `cinematic_stop` (indirect-only, so exempt in `check_hook_callers`; H3 ev 0x1f1d60 / 0x1f1f08, ODST 0x2259ac / 0x2259c8, Reach 0x1af484 / 0x1af4a0) to keep a lock-free flag; costs 2 hooks per game (ODST would need `kMaxHooks` > 16) and a `check_hook_callers` re-run. (c) Native game-thread read inside the HS line is impossible (no script function exposes it).
- Recommendation: (a) in DL5c/d with R-G3-5 first; build (b) only if the playtest shows a bad outcome. On the SEND side a gen3 cutscene death (damage-driven) is reported (R-G3-5).

## 7. check_hook_callers.py (the new-hook gate; mandatory per the Reach lesson)
Command (read-only, 29 s): `python -I tools/shared/check_hook_callers.py mcc-ap "D:/Games/steamapps/common/Halo The Master Chief Collection" halo2:0x8f6a90 halo3:0x354f70 halo3odst:0x399750 haloreach:0x489aac --verbose`. Whole run: `0 FAIL, 0 WARN; 61 hooked targets (10 indirect-only), 1273 direct call sites checked`.
| New target | RVA | Result | Direct call sites (walked instructions) |
|---|---|---|---|
| H2 `unit_die` | 0x8f6a90 | **PASS** 0 fail 0 warn | 0x8f6253 (14), 0x8fb8a3 (9) |
| H3 `unit_die` | 0x354f70 | **PASS** 0 fail 0 warn | 0x34ceef (20), 0x354c0b (15) |
| ODST `unit_die` | 0x399750 | **PASS** 0 fail 0 warn | 0x391216 (20), 0x3993eb (15) |
| Reach `unit_die` | 0x489aac | **PASS** 0 fail 0 warn | 0x47d855 (20), 0x4886f3 (20) |
Anchors that are NOT hooks (no checker run needed): H2 players-list 0x7b8170, H2 cinematic-start 0x6f5420, gen3 engine slot 9 (0xbf68 / 0xc61c / 0x10008; called, never detoured). Rejected-and-unneeded: nothing in this design adds a hook on a small directly-called impl. The DL5 build step must re-run the gate with the real hook tables (the new hooks then appear in `SPECS`), and `check_hooks.py` must still find every signature exactly once.

## 8. Runtime checks (R) per game
R-x-N = every game. Each is a log line in the first observe build (`[deathlink] ev=player_death src=game ... raw=...`), checked by the user playtest, before any friend gets the build.
| # | Game | Check | If it fails |
|---|---|---|---|
| R-x-1 | all | the dying handle equals player 0's unit at `unit_die` entry for a natural death (log both) | fix the datum read (valid-element rule); send stays off |
| R-x-2 | all | the scripted-kill flag is still set at `unit_die` entry when OUR kill (and a mission `unit_kill`) kills the player; raw word logged for natural deaths (expect 0 in the mask) | echo-token fallback: consume any player death within 1.5 s of our post; do not ship without this |
| R-x-3 | all | revert, restart, quit, mission end, `game_won` never produce a player `unit_die` (no spurious DEATH) | add the missing clear to the live state |
| R-x-4 | all | amnesty: with `death_link_amnesty: 3`, deaths in CE, H2, H3 count one sequence (launcher log `2/3`), the 3rd sends, a received DeathLink's kill does not count | launcher bug (pure code, unit-tested) |
| R-H2-1 | H2 | players datum layout (stride 0x224, +0x2c) on a solo mission; first element = the local player | adjust the element rule |
| R-H2-2 | H2 | `+0x10a` readable through `0x8d7000` from the detour; bit 0x20 present for a script `unit_kill` of the player | see R-x-2 |
| R-H2-3 | H2 | the self-check line compiles in the H2 console (`and`, `not`, `game_is_cooperative`, `if`, `>`) and kills, the revert follows normally; no desync in single player | fall back to the CE line (no `and`) + native `H2CoopHold` |
| R-H2-4 | H2 | `[*0x15f4928 + 10]` is 1 during a cutscene and 0 in play; a DeathLink received in a cutscene is held | change the byte or hold on `+8` |
| R-H2-5 | H2 | co-op: nothing sent, nothing received (held), both machines | keep the hold |
| R-H2-6 | H2 | Arbiter missions: player 0 is the Arbiter; death sends | datum rule |
| R-G3-1 | H3, ODST, Reach | players TLS slot / stride / unit offset in play (log the three numbers at the first death) | adjust per-game traits |
| R-G3-3 | H3, ODST, Reach | the first `HS:` post through slot 9: compiled, ran, player killed, no "Skipping command" / compile error line, executed within 2 s | stop; the channel is the whole receive design |
| R-G3-4 | H3, ODST, Reach | `vtable[9]` equals base + anchor RVA at post time; `g_engine` is the live engine after menu -> mission -> menu -> mission | fail closed, `recv=0 why=engine` |
| R-G3-5 | H3, ODST, Reach | a DeathLink received in an in-engine cutscene / a damage death in one: outcome (revert? stuck? ignored?) | build DL5e or hold |
| R-G3-6 | ODST | hub (Rookie) death sends; flashback death sends; flashback entry / exit never does | rule per map |
| R-G3-7 | Reach | Lone Wolf (`m70_bonus`): flag word and won state at each death; the scripted end never sends | add map-specific rule |
| R-G3-8 | H3, ODST, Reach | a death in a vehicle (the biped dies, not the vehicle): sends once | datum rule |
| R-G3-9 | H3, ODST, Reach | `game_is_cooperative` true in a two-player co-op: the line does nothing | add a native co-op count |

## 9. Cross-game behaviour (task 4)
- **Policy / amnesty:** no change (1.1); R-x-4 plus new native tests (below).
- **Kill for an unsupported game:** after DL5 no campaign game lacks support, but the state remains: `LiveGame::Other` = live game with `recv=0` (engine / anchor unresolved) -> `DEATHLINK_DONE: <seq> dropped game`; main menu / between missions -> `dropped not_in_mission` at once.
- **Game switch with a pending kill:** dropped at unload when a tick sees `None`; otherwise dropped by the new game epoch rule (1.2). Both are logged `[deathlink]` and answered `DEATHLINK_DONE ... dropped game_changed|mission_changed|not_in_mission`.
- **DLL routing:** `DeathLinkOnMessage` stays game-blind; `DeathLinkTick` chooses the channel from the live game: CE `PostHaloScript`, H2 `H2PostHaloScript`, gen3 `Gen3PostHaloScript(game, line)`.
- **Caps:** per game; the launcher prints `[ap] DeathLink send unavailable in Halo 3 (no_unit_die_hook)` for the game that failed, not for all.
- **Tests to add (pure):** `test_deathlink_logic.cpp` (game ids, epoch drop, `scriptMask` normalisation helper), `test_pipe_protocol.cpp` (`game=odst|reach`, caps with `game=`), `test_deathlink_policy.cpp` (one counter fed by reports of all five games; `DeathCause` names), `tests/test_deathlink_commands.py` (5 tables).

## 10. apworld / YAML / version (task 5)
- Text today: `mcc_options.py:404` comment "Halo CE only for now; needs a launcher >= 1.2.11"; `docs/FRIENDS-SETUP.md` lines 4, 102 and section 6b say "Halo CE only" and "Halo 2, Halo 3, ODST and Reach have no DeathLink yet".
- New: the option description stays AP's standard (inherited) text; the comment and FRIENDS-SETUP 6b become "all supported games (CE, 2, 3, ODST, Reach); not in co-op; needs launcher 1.2.13 when a non-CE game is enabled".
- **`required_client_version`:** `generate_early.py` adds `ALLGAMES_DL_CLIENT_VERSION = (1, 2, 13)`: when `death_link` is on and any of `h2_enabled`, `h3_enabled`, `odst_enabled` (and Reach once it has an `enabled` option) is on, the world requires 1.2.13 (the max of it and the amnesty rule). Reason: a 1.2.11 / 1.2.12 launcher + DLL on such a seed would silently do nothing in the non-CE games while the player believes DeathLink is on (it would still connect and still send the tag, so friends would be killed by deaths that never come back). CE-only seeds keep 1.2.11 / 1.2.12. `kClientVersionBuild` becomes 13 (`compat.h`); `tests/test_compat_versions.py` and `test_compat.cpp` pin it. slot_data is untouched, so the goldens need no regeneration.
- Note: Reach has no `reach_enabled` option in the apworld yet (`games.py` / the option error text list ce, h2, h3, odst only), so DL5d's apworld part waits for the Reach world step; the DLL and launcher parts do not.

## 11. Rejected alternatives
- Hooking `actor_died` (already hooked in all four) for the player: never reached (no actor).
- Hooking the existing `revert` hooks to detect "all players dead": seconds late and fires on a manual revert and on cutscene skip.
- Polling the player's dead bit from the worker: impossible in gen3 (TLS), racy in H2.
- Calling `unit_kill`'s impl (H3 0x34d520 etc.) natively: needs a game-thread call site; none runs per tick; HS posting needs none.
- A hook on `unit_kill` (script evaluate) to mark "ours": unneeded, the flag already marks it.

## 12. Evidence log (how to reproduce)
`ghidra_query.ps1 -Name <halo2|halo3|odst|reach> -Program <dll> -ScriptArgs <rvas>`: H2 0x784fe0 0x785a50 0x78bd70 0x78bf60 0x8faf30 0x93f990 0x7b8170 0x7b7740 0x8f6a90 0x8fb760 0x91ac10 0x92a500 0x6f5420 0x6f56d0; H3 0x1e218c 0x1e3364 0x1e4d94 0x34d520 0x354f70 0x35433c 0x34cdec 0x102a08 0x1f1d60 0xbf68 0xb468; ODST 0x214990 0x215b84 0x217b58 0x3918c8 0x399750 0xc61c 0xba78; Reach 0x199634 0x19b014 0x19dd8c 0x47caa8 0x489aac 0x10008 0xf26c 0x86cbc. Script-table entries: `check_effect_commands.Image` (entry = name-pointer - 8: ret +0, flags +0x10, parser +0x18, evaluate +0x20, argc +0x38, types +0x3A), identical layout in all four. vtables: scan for the slot-3 function pointer, slot 9 = +0x48. Hook-callers: section 7. Scratch scripts: session scratchpad only.
