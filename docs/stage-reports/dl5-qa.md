# DL5 QA: DeathLink for all Halos (e8e776d DL5a + f643e99 DL5b-d), 2026-12-06

Reviewer: Opus QA, read-only on source. Method: diff read (`git diff e8e776d~1 f643e99`), design (ADR-008 DL5 addendum,
`docs/research/deathlink-all-games.md`, QUESTIONS #32), stage reports dl5a/b/c/d, and `dumpbin /disasm` of the installed
halo2/halo3/halo3odst/haloreach.dll (read-only) at each `unit_die` entry, at both direct call sites of each, and at the gen3
slot-9 functions. Scratch scripts only in the session scratchpad. Gate `run-gates.ps1 -Fast` rerun by QA: see the end.

## Verdict: GO-with-fixes

No blocker. The four pre-hooks are ABI-safe on the bytes of the installed build (checked by hand, both sides of the call), the gen3
post channel is a copy-and-push on lock-free SLists with its string duplicated by the game, and every post is gated by the gen3
live flag. The fixes below are about silent loss of the feature (observe_logging=0), the one DeathLink failure that hurts other
players (ping-pong when the flag read fails), and claims in docs and comments that runtime has not shown yet. Fix M1 and M2 before the
first two-player playtest. M3/M4 can wait for the R-checks but must be decided.

Counts: 0 blockers, 4 majors, 8 minors.

---

## 1. Crash safety of the four unit_die pre-hooks

Prototypes and argument forwarding, from the bytes (imagebase 0x180000000):

| Game | Entry reads (before any write) | Direct call sites, setup | Args | After the return |
|---|---|---|---|---|
| H2 0x8f6a90 | ecx, edx, r8, r9b (`movzx ebx,r9b`); r10 is written first (`lea r10,[rcx+rax]` / `xor r10d,r10d`) | 0x8f6253: ecx, edx, r8, `xor r9d`, `[rsp+20h]`=al; 0x8fb8a3: ecx, edx=-1, r8=0, r9b=1, `[rsp+20h]`=0 | 5 (5th on the stack) | 0x8f6258 `movaps xmm7,[rsp+70h]`, `lea r11` (writes); 0x8fb8a8 `mov ecx,edi` (write) |
| H3 0x354f70 | ecx, r8 (`mov r11,r8`); r10d / r11 written first; `xorps xmm1,xmm1` is a write | 0x34ceef: ecx, edx=-1, r8=0, r9b=1, `[rsp+20h]`=0; 0x354c0b: ecx, edx, r8, r9d=0, `[rsp+20h]`=al | 5 | 0x34cef4 `mov ecx,edi`; 0x354c10 `lea r11` + restores |
| ODST 0x399750 | ecx, dl, r8b (spilled `mov [rsp+18h],r8b`); r9d written first | 0x391216 / 0x3993eb: ecx, dl/edx, r8b only | 3 | 0x39121b `mov ecx,edi`; 0x3993f0 `lea r11` |
| Reach 0x489aac | ecx, dl (`mov r10b,dl` = partial WRITE of r10, later read only as r10b), r8b | 0x47d855 / 0x4886f3: ecx, dl/edx, r8b only | 3 | 0x47d85a `mov ecx,edi`; 0x4886f8 `mov rcx,[rbp+10h]` |

- No XMM argument anywhere: no caller sets xmm1-3 before the call (H2 0x8f61eb-0x8f6206 loads xmm0 only as an argument of earlier
  calls), and no entry reads xmm0-5 before writing it. No float damage value is passed, so nothing our C++ clobbers reaches the original.
- No custom-convention input: R10 / R11 are written before they are read in all four entries (the Reach crash class, inverted, is absent).
- Stack: H2/H3 pass a 5th argument (`[rsp+20h]` at the call = `[rsp+28h]` in the callee) and the detour's 5-parameter `uint64_t` typedef
  forwards it. ODST/Reach take 3; forwarding r9 and the 5th slot copies whatever the caller's outgoing area holds (inside the caller's own
  frame at all four sites: each frame is >= 0x48 bytes), which the original never reads. Harmless.
- Return: `void` in practice; the detour returns RAX from the original unchanged and does nothing after the call (tail position), so even a
  caller that read a volatile after the call would see the original's value. The gate and my reads agree: all 8 sites are clean.
- Hook-callers PASS is meaningful for these targets: each has exactly 2 `E8` sites, no `E9` tail jump, and both were walked. What the gate
  does NOT check is the entry side (a target that reads R10/R11/XMM as a hidden input); I checked that by hand above (m1).
- Work on the game thread: reads under SEH (`player_reads_logic.h`, `TlsBlock`, H2 `ReadPlayerUnit`/`ReadObjFlags`), `printf`, and for
  the player only: `SendAsync` (std::string, a mutex, never blocks on the worker). No DeathLink mutex is taken on the game thread
  (`DeathLinkOnUnitDeath` uses atomics and the lock-free `EchoToken`). Same shape as the shipped CE `unit_death` detour.
- Re-entrancy: no lock is held across `Orig`, so a nested `unit_die` (riders, our own kill arriving through `unit_kill` later in the tick)
  re-enters cleanly; a double report of the same death is absorbed by the 5 s send cooldown. The H2 detour calls one game function
  (`0x8d7000`, `mov edx,[rcx+8]; mov rcx,[rip]; jmp`, bytes checked at install) under SEH, only for the player's own unit (`pu == unit`
  first), so the handle is valid.
- Cost on non-player deaths: one TLS read + the players-array walk (<= 16 elements), no print. Fine.
- H2 `CutsceneFor(H2, false)` on the game thread calls `GetModuleHandleA` (loader data lock, shared); acceptable, noted in m6.

## 2. Gen3 post channel (engine vtable slot 9)

- Bytes (halo3 0xbf68): pop a node from the SList at engine+0x440 (`InterlockedPopEntrySList`), `test rax,rax / je` (empty pool = the
  string is dropped silently), copy the string with a CRT import, push on engine+0x430. Reach 0x10008: null/empty string ignored,
  `malloc(len+1)` + `memset` + `memcpy`, push at +0xC30. Ownership is clean (the game copies; our stack buffer may die after the call),
  and both lists are interlocked, so the call is safe from the worker thread. Evaluation happens later on the game thread in the pump.
- Thread / lock: called from the effects worker with the effects lock held; the anchor scan (`FindUniquePatternInModule`) runs once per
  module instance under `g_mutex`; the module is pinned for check + call; the call is under SEH. Same shape as CE `PostHaloScript`.
- Lifetime: `Gen3NoteEngine` is fed from the slot-3 detours and cleared in `ClearAnchors` (attach / detach). A DLL reload at the SAME base
  with a freed engine object would pass the base compare, but a post also needs `g_gen3Live == game`, which is cleared by shell 2/0xD,
  every `change_immediate`, won and detach before any unload. So the stale-engine window needs a live flag that outlived its mission
  (see m3 for the attach-late cases). Acceptable.
- Wrong game: the kill is stamped with the live game at receipt and posted only through that game's own engine; a game switch drops it
  (`game_changed`, native-tested for every pair). Menu / loading: not live = `not_in_mission`. Cutscenes: accepted by design (#32 a).
- Rate: one post per 5 s cooldown at most, one node of MCC's pool. No depth check like H2's `H2CanPost`; a full pool makes the post a
  silent no-op that ends as `not_observed` (m5).
- Unverified (correctly listed as R-G3-3): that the pump evaluates `HS:` lines in H3/ODST. Static strings agree: each game DLL contains
  exactly one `HS: ` literal, as CE/H2 do. A line queued just before a quit and pumped after the scenario is gone is harmless in Reach
  (documented skip message); for H3/ODST it is not known (add to R-G3-3: post, then quit within the same second).

## 3. Correctness

- Player identification: players array layouts checked against the bytes (H3 `players` 0x1e218c: tls[0x10], data +0x48, stride 0x2f8,
  unit +0x28; iterator 0x13091c: count +0x3c, bitmap +0x50; Reach 0x199634: tls[0x18], data +0x50, stride 0x490, unit +0x28); object
  table expressions match each `unit_die` entry (H3 `tls[0x38]->+0x48`, ODST `tls[0x20]->+0x48`, Reach `tls[0x10]->+0x50`, entry
  `+0x10 + idx*0x18`). H2 matches `unit_die+0x2B` / `+0x57`. AI deaths: `pu != unit` returns before any print or send. Good.
- Co-op: H2 native byte; gen3 `players != 1` (unreadable = held). Receive held in-line by `game_is_cooperative`. Good; R-G3-9 open.
- Scripted-kill guard / ping-pong: our `unit_kill` sets the flag, so the echo is consumed and a scripted death is never sent. BUT an
  unreadable flag word (`ekf = 0xFF`) is sent and never consumed as an echo (M2).
- Revert / restart / quit: the report is made at `unit_die`, never at the revert; a Reset start bumps the epoch (pending kill dropped
  `mission_changed`); quit clears live via change / shell 2 / 0xD. Units removed at quit go through delete, not `unit_die` (R-x-2 confirms).
- Epoch on game switch: correct and tested (`ResolveLive`, `game_changed`).
- Reach Lone Wolf: see M3. ODST hub: hub and flashbacks are campaign loads, Firefight excluded on the load path (`surv == 0`), but not on
  attach-late (m3). `level_advance` ends live until the next Load: correct and conservative.
- Amnesty: launcher-only, one counter across games (`TestCrossGameAmnesty`). Good.
- Launcher 1.2.13 rule: correct for H2/H3/ODST; Reach cannot be enabled in the world yet, so there is no seed for the rule to miss. Note
  that the DLL sends and receives in any of the five games whether or not the seed enables it (m4).

## 4. observe_logging=0 removes the H2 / ODST / Reach unit_die hooks (and H3's when the seed has no Halo 3)

This is a bug-class issue, not an acceptable limit: it disables DeathLink in four games **silently**. No hook installs, so no
`DEATHLINK_CAPS game=...` is ever sent, so the launcher's "send unavailable in <game>" notice never prints; the player believes DeathLink
works, deaths are not sent and kills never land (the receive side needs the same observers: gen3 live state and the engine object, H2 post
anchors). FRIENDS-SETUP section 6b does not mention it. See M1 for the fix. H3's `KeepWhenLoggingOff = SeedOn()` already proves the
mechanism; DeathLink needs the same with a "death_link on" signal.

## 5. Tests and gates

- Good: pure logic (`deathlink_logic`: routing, epochs for every game pair, masks, coop rule), `test_player_reads` on fake memory for all
  four layouts, `test_gen3_post` (spec table, `FormatLine`, verdict order, anchor cache), live-DLL tests that pin the unit_die patterns at
  their RVAs, the strides / flag offsets in the research functions, the slot-9 anchors and vtable slots, and the new `deathlink-commands`
  gate for the kill line in four script tables.
- Weak: the gen3 live-state machine (Load decides, Reset keeps, won / level_advance / change / shell / detach clear, attach-late) lives
  inline in the detours and is covered only by `count('DlLive(false)') >= 4` and a regex (m7). The `DeathLinkTick` routing in
  `deathlink.cpp` (gen3 load counter -> `OnMissionLoad`, caps flush after reconnect) has no test (m7). The hook-callers gate has no
  entry-side check (m1).

---

## Majors

**M1. observe_logging=0 silently turns DeathLink off in Halo 2, ODST, Reach (and Halo 3 when the seed does not enable H3).**
`module_observer.cpp:372` (`ObserverWanted(..., keepWhenLoggingOff)`), `h2_observe.cpp:863` (no keep callback), `odst_observe.cpp:732-734`,
`reach_observe.cpp:709-711` (`nullptr`), `h3_observe.cpp:705` (`SeedOn()` only). Fix: give the DLL a "DeathLink on" signal (the launcher
already knows `death_link` from slot_data when it adds the tag, `ap_bridge.cpp:804`): send a pipe line such as `DEATHLINK_SEED: 1` after
slot connect and on HELLO, store it in an atomic in `deathlink.cpp` (`DeathLinkSeedOn()`), and make `keepWhenLoggingOff` return
`DeathLinkSeedOn()` for H2 / ODST / Reach and `SeedOn() || DeathLinkSeedOn()` for H3 (telemetry lines stay silenced by `Send`, as for H3
today). Also make the launcher print one line when `death_link` is on and no `DEATHLINK_CAPS` arrived for a game whose DLL loaded, and
add the rule to FRIENDS-SETUP line 89 and section 6b. Native test for the keep predicate; Python test that every observer passes one.

**M2. An unreadable flag word is sent and is never an echo: two players can ping-pong.**
`deathlink_logic.h` `EchoToken::Consume` returns 0 for `ekf == 0xFF`, and `DecideSend` sends `0xFF`. If a new game's flag read fails at
runtime (the offsets are V from static reads but R-unverified: R-H2-2, R-G3-*), every kill we apply is reported back as a fresh death;
two such players re-kill each other about every 5-8 s (DLL 5 s cooldown, launcher 3 s gap) until one quits. Fix: in
`DeathLinkOnUnitDeath`, while the echo token is armed, consume a `0xFF` death as the echo (`Done(..., "applied")`, never sent), and
optionally make `DecideSend` return a new `SendRule::Unreadable` (not sent) for 0xFF in the non-CE games until their R-checks pass.
Native tests: armed + 0xFF -> consumed; not armed + 0xFF -> current rule.

**M3. The Lone Wolf rule rests on an unverified claim, and the likely behaviour contradicts #32 (c).**
`reach_observe.cpp:608-610` comment, dl5d report "Its scripted end is a `unit_kill` (flag 0x20: never sent)". In `m70_bonus` the player
normally has exactly one death, and it is the ending; it is most likely a real damage death (flag 0) that happens BEFORE the script's
won / credits transition, so it will be sent every time anyone finishes Lone Wolf. That is the opposite of "scripted end never sends".
Fix: mark the claim H (not V) in the comment, report and PLAYTEST; ask the user whether finishing Lone Wolf should send. If not, add a
map rule (Reach map id of `m70_bonus` -> `SendRule::Scripted`-like hold on send, receive unchanged), decided before R-G3-7 rather than
after a room full of players dies at someone's Lone Wolf ending.

**M4. User-facing text promises cutscene safety the gen3 games do not have.**
`docs/FRIENDS-SETUP.md` 6b: "When it kills you: only in a campaign mission, ... never in a cutscene" and "cutscenes ... are not sent", for
every game. For H3 / ODST / Reach `CutsceneWithoutNative` returns 0 (#32 a): a received kill can land in a cinematic and a non-scripted
cutscene death is sent. Fix: say "Halo CE and Halo 2: never in a cutscene; Halo 3, ODST, Reach: a DeathLink can land during a cutscene
(being measured)", and add the observe_logging rule (M1) to the same section.

## Minors

- **m1.** `check_hook_callers.py` covers only the caller side. Add an entry-side walk (from each hooked target's entry, track R10, R11,
  XMM0-5 and flag any read before a write) so a future hook on a custom-convention function fails the gate. All four unit_die entries pass
  by hand (table above).
- **m2.** `DeathLinkReportCaps(nullptr, ...)` from `InstallFields` relies on all observers and `EffectsTick` running on the single worker
  thread (`dllmain.cpp:546-550`); `g_caps` is unsynchronised. Correct today; say so in `deathlink.h` next to `DeathLinkReportCaps`.
- **m3.** Attach-late marks ODST live for any `c == kCampaignId` scenario without the `surv == 0` test the load path uses
  (`odst_observe.cpp:718-719`), so Firefight becomes live when the DLL attaches mid-Firefight; Reach attach-late (`reach_observe.cpp:695-697`)
  skips `GateOf(g).ok()`. Fix: apply the same gate as the Load path.
- **m4.** DeathLink acts in every installed game, not only the ones the seed enables (a CE-only seed player who opens Halo 3 sends and
  receives). Probably intended; state it in 6b or gate `IsLive` on the seed's game report where one exists.
- **m5.** Gen3 has no pool-depth check before popping a node from MCC's free list (H2 has `H2CanPost`); an empty pool drops the line and the
  kill ends `not_observed`. Low risk at one post per 5 s; log a distinct reason if the R-checks ever show `not_observed` with a live player.
- **m6.** `H2CutsceneState(false)` calls `GetModuleHandleA` on the game thread inside `unit_die`; compare against `g_dlMod` alone (the
  module cannot unload while its own code is running) and drop the loader call.
- **m7.** Extract the gen3 live-state transitions into a pure helper in `*_observe_logic.h` (inputs: start kind, campaign gate, won, change,
  shell msg, attach) and test them (no re-live on Reset after won, Load clears won, Firefight never live, attach-late). Today they are four
  hand-copied inline blocks checked by a `count() >= 4`.
- **m8.** Settle for gen3 starts when the worker sees the load counter, which is bumped at `game_start`; if a gen3 load screen lasts > 8 s,
  a kill may post while loading. The kill line self-checks (no player -> no kill) so it is harmless but becomes `not_observed`. Add to
  R-G3 checks: receive at load + 5 s on a long load.

## What I verified vs not
- Verified (bytes): prototypes, argument registers, stack args, entry liveness, 8 call sites, slot-9 bodies, players / object layouts for
  H3 and Reach, H2 unit_die +0x2B / +0x57 anchors.
- Not verified (needs the playtest, as the stage reports say): every R-check, especially R-G3-3 (the first gen3 `HS:` post), R-G3-7
  (Lone Wolf), R-G3-9 (co-op element count), R-H2-2 (flag word).

## Gate (QA rerun)
`powershell -File tools/run-gates.ps1 -Fast`: exit 0, all 12 run gates PASS (hook-callers 0 FAIL / 0 WARN, 61 hooked targets, 1273
direct sites; deathlink-commands 46 entries, 0 problems; apworld-tests OK, skipped=1). mod-build / native-tests / release-package were
skipped (-Fast); the DL5d report says the full gate ran once after DL5d. It must run again after the fixes, because they touch the DLL.
