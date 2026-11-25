# QA: Item effects phase B research (2026-11-25)

Scope: `docs/research/item-effects-phase-b.md` + stage report `item-effects-b-research.md` (d565f21), with the QUESTIONS #17 decisions (fallbacks now + clone spike;
drop on the ground; `cheat_spawn_warthog` evaluate as the native gateway; sound + in-memory hud message text).
Method: own Ghidra reads (scratch copy of `re-projects/halo1`, `-noanalysis -readOnly`, plus two read-only scratch scripts: caller tree, scalar search),
`rb` reads of halo1.dll (HS function table, float constants), the 10 campaign maps (`maplib`) and `data/ui/localization/*.bin`. No game run, no MCC writes, no repo edits besides this file.

**Verdict: GO to implement B1-B3 and the sound half of B4, with the conditions below. NO-GO for the hud message text rewrite as specified (B1).**
Most V claims hold. The two real problems: the help-text design cannot work as written, and the gateway's thread claim is wrong (the risk level is the same as phase A's, not lower).

## Blocker
**B1. Hud message text rewrite + `0xad9d48`: as specified it shows nothing, or the map's original objective text (V code, R which path draws).**
1. `0xad9d48` only stores the index when `*(u8*)(DAT_182ea3270+1)` is set. That byte is the HS global state of `show_hud_help_text` (evaluate 0xb1e888, V by the HS table), initialised to **0** at every map start (0xb129a0). Only a map script turns it on. So in most missions the call is a no-op.
2. While that byte is 1 the help text is drawn **continuously** (renderer 0xadb438: `flag && 0xad9cf4() != 0`). `hud_clear_messages` (0xb1f3d0 -> 0xadac3c) clears other hud message slots, **not** the help text (+0x1168 is untouched). The research's "clear after ~4 s with `(hud_clear_messages)`" therefore never hides it; you would need `(show_hud_help_text false)`, which also kills a10's tutorial text if it was on.
3. MCC draws localized text, not the tag text, when it has a key: 0xadb438 calls 0x8ebd0 with `"%s_hud_messages_%d_%d"` (map, message, element) and, if found and `0xa9b744()` is 0, draws the string-table text instead of the tag blob. Keys `<map>_hud_messages_<i>_0` exist (`DBG_BLNK_Global.bin`) for **every** message of b30, b40, c10, c20, c40, d20 and d40, and their English texts are in `EN_Halo1.bin` (e.g. c10 0 ">> Locate Captain Keyes"). Every slot the research picked, except a10, is keyed. So the player may see "Locate Captain Keyes" instead of "Sniper Rifle Drop". `0xa9b744` reads three globals (one may be the classic/remastered toggle); which path is live is R and may change when the player switches graphics.
4. The text length comes from the message's elements (`message elements` type/data bytes, data = character count including the NUL), not from the gap to the next message. The a10 slot "101 chars" (`tutorial_looking_choose_2`) is 5 panels: text 43, icon, text 35, icon, text 24. Fine for c10 obj_find (24 incl. NUL), wrong for every multi-panel slot.
5. `+0x1168` and the flag sit in game state (0xacd75c allocations), so a checkpoint during the notice stores them. After a revert the help text can come back with the restored original message text and stay up.
6. `0xad9cf4` / the renderer do not bounds-check the index (`index * 0x40` into the messages block): the index must be `< count` of that map's `hmt `.

Fix options (pick one, then re-QA): (a) **sound + engine flash only** for now (recommended, everything else in B4 is verified); (b) probe in game with
`hud_set_objective_text`'s native `0xad9dcc` (self-expiring: duration = hud globals +0x11C + +0x11E, no flag needed, single-panel messages only) and check which text source is drawn in both graphics modes;
(c) a detour of the MCC lookup `0x8ebd0` that returns our UTF-16 string for a reserved (map, index), with no tag write and nothing to restore. Any tag-text write needs an exit path that restores it (teardown 0xD, quit, unload).

## Major
**M1. Gateway thread claim is wrong (V); the safety level equals the engine's dev console and phase A, not "the sim tick's HS update".**
The posted line runs synchronously: frame function 0x96480 -> pump 0x94590 -> 0xb21470 (compile) -> 0xacad70 (new HS thread, type 2) -> 0xacbb84 (runs it to completion) -> evaluate.
The per-tick HS update is a different path: game tick 0xaaf7d0 -> 0xacac10 -> 0xacbb84, reached from 0xac29c0 <- 0x89f00 <- engine vtable method 0x85190. The frame path is 0x96480 <- 0x879b0 (frame callback registered in 0x8c800).
So the detour runs exactly where the research says a frame hook would run ("racy, H"). Statically I could not prove whether the two paths share a thread: 0x89f00 takes critical section 0x1ba3ab8 when `DAT_181b7aa84 != 0`, and the frame path does not take it.
Mitigation that holds: the in-game dev console (0xba9a3c -> 0xb21470) uses the same synchronous path, and its cheats (`cheat_spawn_warthog` -> 0xb21a54 -> 0xb21e84 -> object_new) run there, so the gateway is as safe as the engine's own console and as phase A's posts.
Do: correct section 1.3 / 0.1 of the research; log `GetCurrentThreadId()` in the detour plus once from the existing frame-path code in the first build (R); treat the phase A in-game session (posts compile and run) as a prerequisite, since the gateway depends on the same post.

**M2. The detour must always pop the HS stack, or the game hangs (V).** 0xacbb84 loops on the thread's stack depth (`+6`) and calls the evaluate again while it is non-zero. If the detour does not call `0xacbfac(thread, 0)` (for example an exception path), the loop never ends.
Call it unconditionally (after `__try/__except`, not inside the `__try`), with `param_2` (thread handle). The evaluate signature is `(i16 function_index, u32 thread, bool initialize)` (cf. 0xb1f3ec).
Also: the gateway skips the original, which breaks mcc-ap rule 2 ("detours call the original, never skip it"); record the exception in an ADR. Resolve the target from the HS function table, not from a body pattern: entry at RVA 0x1895240
`[ret 4][name "cheat_spawn_warthog"][parser 0xbfbc30][evaluate 0xb1b950]`, argc 0, no flags (V). The 27-byte body is the same as `cheat_active_camouflage` (0xb1b988) except the rel32 targets, so a body signature is fragile. The detour must not take `g_mutex` (the 0xD teardown detour takes it on the same thread). Use a lock-free op queue and `SendAsync` only.

**M3. Several natives have no null or type check: validate every handle and tag before calling (V).**
- `0xb9dc40(unit)` uses `handle & 0xffff` and dereferences `P+0xA0` with no -1 check (null deref on a missing unit, wrong object on a stale index). Call it only after `0xb389a4(unit, 3) != 0`. `0xb9db90` is the same.
- `0xb32f00(tag, -1, gain)` checks only `tag != -1`, then `0xa9b648(tag)` and **writes +0x90/+0x94 into that tag's data**. A non-`snd!` id corrupts another tag. Resolve by name **and** class `snd!` at mission load.
- `0xb35f80` indexes `PTR_PTR_18189bf50[*(i16*)tagdata]` (object type) when `DAT_182b236e0 == 2`. Pass only `weap`/`eqip` ids resolved by name+class.
- `0xb76ce4`/the direct ammo write read `magazines[0]` via the tag pointer; a weapon with `magazines.count == 0` (energy sword) gives a null tag pointer, so `+10` would be read from address 10. Check the count.

**M4. Fallback pool contains weapons the player cannot use (V, maps).** The coverage table lists "fuel rod gun" for a50, b30 and b40, but those maps only have `weapons\fuel rod gun\hunter fuel rod` (the Hunter's arm cannon, magazine 0/0/0). The player fuel rod (`weapons\fuel rod gun\fuel rod`) exists only in c40, d20 and d40.
The energy sword is listed as a power weapon (a50, b30, b40, c40), but it has no magazine and cannot be wielded by the player in the campaign. Also present as `weap` and excluded: `characters\sentinel\sentinel`, vehicle guns.
Fix: the generated table uses an exact-name allowlist of player weapons (assault rifle, pistol, plasma pistol, plasma rifle, needler, sniper rifle, shotgun, rocket launcher, flamethrower, `fuel rod gun\fuel rod`). With that list the 27/40 count and the fallback outcomes are unchanged (a50/b30/b40 rocket/sniper fallbacks never needed the fuel rod).

## Minor
- m1. **Ammo frame and semantics V, with corrections.** `+0x286` = reserve excluding loaded (0xb74c74: `reserve = rounds_total_initial - loaded`), `+0x28A` = loaded; per-magazine stride 0x14; clamps magazine `+8` / `+10` (0xb76ce4). Two things the research does not mention: the engine's setter 0xb76ce4 also writes a second pair at `+0x288`/`+0x28C` and writes `+0x286/+0x28A` only when `*(u8*)(P+0x2EC) == 0`, and 0xb7b364 marks the weapon with 0xc0a50c after a write. Write both pairs (or call 0xb76ce4 with 0x7FFF/0x7FFF, which clamps to the tag maxima itself), then call 0xc0a50c(weapon). Gate the refill on `loaded max > 0`, not on `magazines.count > 0`: plasma pistol, plasma rifle and fuel-rod-like guns have count 1 with all zeros. Energy battery: 0xb7b44c writes `P+0x208 = 1 - fraction` for energy weapons, so a full battery is `P+0x208 = 0.0` (H; test).
- m2. **Grenade cap is known (V):** globals `grenades[i].maximum count` = 4 for both types in all 10 maps (matg +0x128, element 0x44). Use it instead of "12".
- m3. **Camo expiry exists (V).** Per tick 0xad1530 -> 0xad6838 decrements player `+0xD0/+0xD2`; at 0 0xad6988 clears unit `+0x1D4` bit 2. So `0xad66c4(player,0,900)` ends after 30 s by itself. Bit 4 (set via 0xad692c in one branch) is not cleared there; harmless.
- m4. **Drop heading:** 0xb21e84 calls `atan2f(fwd.x, fwd.y)` and places at `(cos, sin)` of that. Taken literally that mirrors the heading across the diagonal unless the decompiler swapped the arguments. Copying it gives the engine cheat's behaviour, whatever it is. Check in game that the drop lands in front; otherwise use `atan2f(fwd.y, fwd.x)`. A simpler option for "Weapon Drop": call `0xb21e84(entry, 1)` itself (engine code, tag-default ammo via 0xb74c74, e.g. sniper 4+8). Own placement is only needed when we also want full ammo.
- m5. **Vehicle and cutscene gate.** QUESTIONS #15 says "no vehicles": the ops need a V "unit is seated" field (not given). A drop at `pos + 1.5` while seated lands inside the vehicle hull. The cinematic flag (`*(u8*)(*DAT_182ea0208 + 10)`) is cited from A and was not re-verified here.
- m6. **Zero-hook variant (globals cheat list write) = NO-GO:** it writes globals tag data that persist for the map session and changes `cheat_all_weapons`. Keep it out of the plan.
- m7. **Ops while paused:** the console thread runs synchronously even while the game is paused (no sleep involved), so natives (drops, shields) apply in the pause menu. Hold ops while paused, like the timers (phase A m6).
- m8. **Clone spike (Q1):** appending a tag-table entry and cloned `weap` data are tag-data writes. The loader re-reads tag data on each map load (0xa9ae28), but keep the spike in a throwaway session, never in a playtest package, and add a "same map restarted without reload" check.

## Verified OK
| Claim | Result | Evidence |
|---|---|---|
| (1) 0xb1b950 = `cheat_spawn_warthog` evaluate, 0-arg, void | V | HS table entry at RVA 0x1895240 (see M2); body `0xb21a54(); 0xacbfac(param_2,0)`; 0xb21a54 -> 0xb21e84. |
| (1) reachable via the post with no tag args | V | no argument -> no `references` lookup; parser 0xbfbc30 shared with other 0-arg cheats. Thread: see M1. Re-entrancy: only HS evaluation calls it; the dev console typing the cheat would consume an op (acceptable). |
| (2) placement `0xb35ebc(buf,tag,-1)` + `0xb35f80(buf)` -> handle | V | buffer used up to 0x8C (memset 8..0x8C + 4x12 bytes from 0x5C); 0xad3a8c uses a 0x90 stack buffer and tests the returned handle; owner -1 -> `0xb389a4(-1)` = 0 path. |
| (2) P-frame = pool + 0x34 + off | V | 0xb389a4; every ammo writer (0xb7b364, 0xb74c74, 0xb76ce4, 0xad3a8c) uses `pool+0x34+off+0x286/0x28A` or pool-abs 0x2BA/0x2BE. |
| (2) maxima from the tag | V | weapon +0x4F0 magazines (0x70), +8 reserve max, +0xA loaded max; map values pistol 120/12, AR 600/60, sniper 24/4, shotgun 60/12, rocket 8/2, needler 80/20, flamethrower 600/100, fuel rod 24/4. |
| (3) overshield 0xb9dc40 | V | refuses above 1.0; flag `|= 0x10`, 0 -> 0.01, stun = 0, 0xc09fac(unit,0x80). Tick 0xb9d188: +0.0333/tick to 3.0, decay 0.00074074/tick to 1.0 (constants read from the DLL: 30.0, 0.033333, 0.00074074, 3.0, 1.0). |
| (3) camo 0xad66c4(player,0,900) | V | refuses on missing unit or camo bit already set; `player+0xD0 += ticks`; expiry m3. |
| (4) stun i16 at P+0xC0, 30 ticks/s, recharge only at 0 | V | 0xb9d188: below the cap, recharge only if `P+0xC0 == 0`, else `--` when role (P+0x04) is 0 or 3; bit 0x1000 is cleared every tick anyway. The engine itself writes `shield = 0, stun = 10` per tick for the player under skull 0x1d (same function): a direct precedent for the Shields Down hold. Damage side (0xba01f8) not re-derived. |
| (5) sound 0xb32f00(tag,-1,1.0) 2D | V code / R audible | -1 -> 0xb32e70 -> 0xb4abfc; gain clamped 0..1; the 5 cue tags (`pickup_health`, `shield_charge`, `shield_depleted`, `forward`, `pistol_ammo`) are `snd!` in all 10 maps. See M3 for validation. |
| (6) coverage 27/40 | V | sniper a30 a50 b40 c40 d20; shotgun c10 c20 c40 d20 d40; rocket b30 b40 c10 c20 c40 d20 d40; magnum 10/10. Overshield eqip 7/10, camo eqip 5/10. Pool corrections in M4. |

## GO / NO-GO per mechanism
| Mechanism | Verdict | Conditions |
|---|---|---|
| Gateway (detour 0xb1b950, trigger `(cheat_spawn_warthog)`) | **GO** | M1 (doc fix, thread-id log, phase A post proven first), M2 (always pop; HS table resolve; ADR exception; no `g_mutex`), queue drained only by the detour, ack only after the op ran. |
| Weapon Drop (on the ground) | **GO** | allowlisted `weap` by name+class (M4, M3); player/unit validated; held while dead, seated, in a cutscene or paused (m5, m7); heading check (m4). |
| Ammo refill | **GO** | m1 (both pairs or 0xb76ce4, then 0xc0a50c; `loaded max > 0`; energy battery H). Grenades capped at 4 (m2). |
| Overshield 0xb9dc40 | **GO** | unit validated first (M3); the second-overshield `P+0xA0 = 3.0` write is fine (decay branch handles it). |
| Camo 0xad66c4 | **GO** | none beyond the gate; expiry V. |
| Shields Down hold (P+0xA0 = 0, P+0xC0 = N, clear 0x10, then 0xb9db90) | **GO** | unit validated, alive; `N <= 32767`. |
| Sound cue 0xb32f00 | **GO** | `snd!` class check (M3); R audible in MCC (FMOD). |
| Hud text rewrite + 0xad9d48 | **NO-GO** | B1. |
| Zero-hook cheat-list write | **NO-GO** | m6. |
| Fallback table | **GO** | with the M4 allowlist; notice names what dropped. |
| Clone spike | GO as a spike only | m8; not shipped. |
