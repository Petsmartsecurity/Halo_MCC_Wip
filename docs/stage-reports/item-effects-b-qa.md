# QA: Item effects phase B build (2026-11-25)

Scope: fork 6d847b6 (`mcc-ap/`), root 59cfb02, stage report `item-effects-b.md`, ADR-005 "Phase B", against the research QA `item-effects-b-research-qa.md` (B1, M1-M4, m1-m8).
Method: code read of the diff; own Ghidra decompiles (scratch copy of `re-projects/halo1`, `-noanalysis -readOnly`) of all 20 resolved natives plus 0xb21e84 / 0xad0174 / 0xb08f3c;
read-only `maplib` pass over the 10 campaign maps (drop chains, magazines, cue tags); golden diff vs 6d847b6^; `tools/run-gates.ps1`. No game run, no MCC writes, no code edits.

**Verdict: GO for packaging a supervised playtest**, with the playtest conditions at the end. No blocker. One Major (a reinstall while an op is in flight stalls every effect item until MCC restarts) should be fixed before an unsupervised session; it is rare and recoverable, so it does not block a supervised one.

Gates: all 21 PASS (incl. `effect-natives` 23 symbols, `effect-commands` 15 effects / 9 native, `mod-build`, `native-tests`, `apworld-tests`).

## Blocker
None.

## Major
**M1. An uninstall/reinstall during an op in flight leaves `g_inflight` active forever: every effect item (native and HaloScript) is then held until MCC restarts.**
`UninstallNativeEffects` (effect_native.cpp:507) and `InstallImpl` (:425) call `g_slot.Reset()` (state -> Idle) without telling `effects.cpp`. `PollNative` (effects.cpp:71, :95) then never clears it: `Take` needs Done and `Cancel` needs Requested.
`StartNative` (:110) sees `g_inflight.active` and calls `g_queue.Failed`, which puts the item back at the FRONT (effect_queue.h:108), so `Tick` emits the same item every 2 s and no other item, HS or native, ever runs again in this process. Nothing is logged after the first time.
Scenario: an item is posted, the player quits to the MCC menu in the same frame (or the pump drops the line while the engine tears down). The monitor sees the engine object change within 2 s, before the 3 s timeout, and reinstalls (dllmain.cpp:466-472). The same happens if the gateway already finished (Done) but the 100 ms tick had not taken the result yet: the op ran and is never acked.
Not a loss (the launcher keeps the items in flight and re-sends them after a restart) and not a crash, but every effect stops silently. PLAYTEST already asks for "quit to the menu with an item queued", which is the trigger.
Fix (small): in `PollNative`, if `g_inflight.active` and `NativeSlot().Peek() == Idle`, drop the in-flight record and call `g_queue.Failed(a, now)` (worst case a Done result is lost and the op repeats once: harmless for every op built), plus a native test with a fake reset.

## Minor
- m1. **Premature re-ack while an op is in flight.** `Tick` puts the index into `m_applied` when it emits the apply (effect_queue.h:159); for native rows the op runs later, and a deferral re-inserts it every 2 s. A launcher re-send in that window gets `AlreadyApplied` -> `EFFECT_APPLIED` (effects.cpp:56) before the op ran. If the op then stays deferred and the game closes, the item is gone. The window is small (100 ms per retry; the launcher re-sends only on the first DLL connect of a launcher run). Fix: skip the re-ack while `g_inflight` holds that index or it is pending again (return Duplicate).
- m2. **Head-of-line blocking.** A deferred native op goes back to the front of the queue, so it blocks every item behind it: a drop or ammo refill while seated (the whole d40 warthog run, b30/a50 vehicle sections), camo while a picked-up camo runs, ammo with no weapon. Nothing is lost, but a Medkit or a later item waits too. Consider re-queuing a deferred item at the back, or skipping to the next item whose condition is not the one that failed.
- m3. **Pause (research QA m7) not honoured.** Documented as a known gap (ADR-005 B.9, PLAYTEST). The ops are harmless while paused (ramps and timers are per tick), but the item can be used up without the player seeing it. OK for a supervised test.
- m4. **Ammo on zero-maximum magazines (research QA m1).** `FillWeapon` calls `0xb76ce4` whenever `magazines.count` is 1-8 (effect_native.cpp:268). For plasma pistol / rifle (count 1, maxima 0/0; a10 drops a plasma rifle for sniper, shotgun and rocket) it clamps to 0 and writes 0 into `+0x288/+0x28C` (and `+0x286/+0x28A` when `+0x2EC` is 0). These are 0 anyway for energy weapons (0xb74c74), so it is harmless, but the condition said "gate on loaded max > 0". The copy is gated; the call is not.
- m5. **"Nothing written into tag data" is not literally true.** `0xb32f00` writes the sound tag's runtime fields `+0x90` (next allowed time) and `+0x94` (last handle) (V decompile). It is the engine's own bookkeeping on every `sound_impulse_start`, so it is fine, but ADR-005 B.5 and the stage report should say "no tag data written by our code".
- m6. **Drop heading deviates from the engine (research QA m4).** The engine cheat computes `atan2f(fwd.x, fwd.y)` and places at `(cos, sin)`: with MSVC's `atan2f(y, x)` that is `(fwd.y, fwd.x)`, mirrored across the diagonal. The DLL uses `(fwd.x, fwd.y)` (effect_native.cpp:326-334), which is "in front" if `0xb37f98` returns the facing vector. This is the right choice, but it is R. The PLAYTEST item covers it. Also R: ground contact at +0.8 z near walls or ledges, and whether the engine garbage-collects an unowned weapon before pickup.
- m7. **Docs.** The stage report and ADR say "19 signatures": the source has 20 `kPat*` (+2 RIP globals + gateway = 23 pinned). The option text says "on foot (drops, ammo)"; grenades are on-foot too.
- m8. **Version skew.** A phase-B seed on a phase-A DLL answers `EFFECT_SKIPPED` for 81003-81010 (UnknownId): the items are silently lost from the player's point of view (research A m8, client version gate, still open). This does not matter while the package is built together.
- m9. `g_failCount` (effects.cpp:23) is erased only on Applied, so skipped indexes stay in it. Negligible.

## Research-QA conditions
| Condition | Status | Evidence |
|---|---|---|
| B1 hud text NO-GO | honoured | no `0xad9d48`/`0xad9dcc`/hud code in `HaloAP_DLL` |
| M1 doc fix, thread-id log | honoured | research 0.1/1.3 corrected; detour logs `GetCurrentThreadId` 3x (effect_native.cpp:384), worker once (effects.cpp:111). Phase A in-game proof is still open: it is a playtest prerequisite (below). |
| M2 always pop, HS-table resolve, ADR exception, no `g_mutex` | honoured | pop after the guarded part, unconditional (:392); `N.popStack` is non-null whenever the hook is installed. Resolve: name string (leading/trailing NUL) -> unique entry with two code pointers, ret 4, argc 0 -> evaluate; body bytes + call/jmp targets == signatures (:168-212; gate reproduces it). V decompile: `0xb1b950` = `0xb21a54(); 0xacbfac(param_2, 0)`, so the detour's `pop(thread, 0)` is exactly the original epilogue. ADR-005 B.3 records the exception. The detour touches only `g_slot`/`N`. |
| M3 validation before each native | honoured | Validate (:222): cutscene byte, player (0xb21e34 skips players without a unit), datum (salt-checked 0xbbb8d0), `0xb389a4(unit, 3)`, type +0x70 == 0, dead 0x4 at +0xC2, parent +0xD8 for on-foot ops. Weapons are looked up with mask 4, the tag count is read before `0xb76ce4`, `snd!`/`weap` tags are found by exact name through the engine iterator. |
| M4 exact-name allowlist | honoured | chains + `IsPlayerWeaponName`; maps: never hunter fuel rod / energy sword. Picks: a10 plasma rifle for sniper/shotgun/rocket; sniper real in a30 a50 b40 c40 d20, else rocket; shotgun real in c10-d40, else needler; rocket real b30-d40, else plasma rifle; magnum 10/10. Cues `pickup_health`, `shield_depleted` present as `snd!` in all 10. |
| m1 ammo | partly (m4 above) | both pairs + `0xc0a50c`; battery `0xb7b44c(w, 1.0)` -> `P+0x208 = 0` for energy weapons (V) |
| m2 grenade cap 4 | honoured | `GrenadesAfterPack`; offset +0x2FC V (0xad0174) |
| m3 camo expiry | n/a | 900 ticks; a second camo defers (0xad66c4 refuses when +0x1D4 bit 2 is set, V) |
| m4 heading | changed (m6 above) | R in playtest |
| m5 vehicle / cutscene | honoured for drops/ammo/grenades; overshield/camo/shields down apply to the biped (documented) | parent +0xD8 V (0xb37de0: -1 -> own position); cutscene byte V (0xac62b0 sets `[*0x2ea0208 + 10] = 1`) |
| m6 zero-hook list write | not built | - |
| m7 pause | not honoured (m3 above) | documented gap |
| m8 clone spike | not in the fork | - |

## Verified (V = decompile / file bytes)
- **All 20 signatures** resolve uniquely to the functions the comments name (gate pins; I decompiled each). Typedefs match the decompiled parameters: `0xb76ce4(index, _, loaded, reserve)` clamps loaded to magazine +0xA and reserve to +8 and writes `+0x28C/+0x288` (and `+0x28A/+0x286` when byte `+0x2EC` is 0); `0xad66c4(player, kind<=1, ticks)`; `0xb32f00(tag, -1, gain)`; `0xb9dc40(unit)` refuses above 1.0, sets 0x10, zeroes stun; `0xb9db90` sets 0x8, plays the unit's depleted effect.
- **Placement:** buffer offsets +0x1C/+0x20/+0x24 = position (0xb21e84 locals at f8-dc/d8/d4), owner -1 -> no owner; `0xb35f80` indexes the object-type table with the tag's first short, so it gets `weap` only. The DLL does not copy the player's fwd/up into +0x40..+0x4C as the engine cheat does (default orientation: cosmetic).
- **Tag iterator** 0xa9b43c: `+8` index (0), `+0xC` result, `+0x10` class compared with the entry's three class slots; returns the full tag id, the DLL passes the low 16 bits to name/data (V).
- **Re-entrancy / console typing:** only HS evaluation calls the evaluate. A typed `(cheat_spawn_warthog)` runs `TryStart`: it either runs our pending request (same path, harmless) or just pops. Never a warthog, never a hang. A stale post that arrives after a timeout finds the slot Idle or a newer request: still at most one execution per request.
- **Dead / cutscene / vehicle / load:** deferred (held, retried every 2 s, 10 s gap not consumed). A revert restores the checkpointed overshield/camo/ammo state, so the item is spent (same "lost on revert" rule as phase A). A post during teardown times out after 3 s and is retried, except for the M1 case.
- **SEH:** `RunOp` covers validation and every native call; `PlayCue` has its own `__try`; the pop is outside both. An exception inside an engine native is swallowed (the engine state can be half-written; acceptable with the retry limit of 5).
- **Trap ack semantics:** native Shields Down is now at-least-once (acked after the op). A repeat after a crash between op and ack is harmless. It can be lost only through m1 (narrow) or a revert (by design); 5 hard failures / Unsupported send `EFFECT_SKIPPED` (logged, not silent). HaloScript traps keep ack-before-post.
- **apworld:** 78 non-effects golden cases byte-identical vs 6d847b6^ (same `datapackage` and `source_commit`), only the 18 `effects_*` cases changed. Items only added (81003-81010, all `filler`, weights 1/1/2/1/2/2/3/3), Shields Down 81101 `trap` unchanged, retired 81002/81104/81105 kept; FROZEN literal table extended. With the option off no effect item is generated (test).

## Conditions for the supervised playtest
1. Run the phase A HS items first in the same session: the gateway depends on the same `HS:` post (research QA M1).
2. Record the startup line (`op mask 3fe`, `sound cue on`) and both thread ids.
3. Do not quit to the menu with an item in flight until M1 is fixed, or do it on purpose once and check that later items still apply (M1 shows as "nothing applies any more").
4. Check the PLAYTEST phase B list as written: drop in front + full ammo, plasma battery refill, overshield decay, camo 30 s, Shields Down 5 s and the doubled depleted sound, items while seated (they wait, and others wait behind them: m2).
