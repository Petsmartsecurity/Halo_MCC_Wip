# DL0 QA (T2, Opus): DeathLink design (deathlink.md, ADR-008 draft, QUESTIONS #29)

Scope: design only, read-only review. Ghidra (halo1.dll) and a read-only type-check against the live halo1.dll were run. No code, install or DLL was written.
**Verdict: GO-with-fixes for DL1.** No blocker. Fix M1 and M2 in the DL1 brief (design text) before code starts. The minors can be done during DL1.

## Verified (evidence)
- `unit_kill` evaluate 0xb1a828 runs `FUN_180b389a4(h,3)` and then `+0xC2 |= 0x20`. In 0xafbe54 the null-object fallbacks give `+0xF6 -> 0xC2`, so the typed pointer is raw+0x34. The word is the same one kill_hook reads as obj+0xF6 and effect_native reads as `kObjFlags` (dead bit 0x04).
- Ordinary deaths carry no kill flag. h1 telemetry: 10,376 deaths with `ekf` 0x00, 145 with 0x20, 37 with 0x40. Excluding 0x20 therefore cannot hide normal player deaths.
- XrefsTo shows `unit_death` 0xb04564 has exactly 3 callers:
  - 0xb02f58, the damage path;
  - 0xafbe54, feign expiry: `unit_death(u,0)` only after a feign whose timer hit 0 at health <= 0;
  - 0xb03cd4, a player-kill (`players[i]+0x64` -> `unit_death(unit,0)`). It is reached only through 0xad31a8 <- 0xaa8da8, which is gated on `DAT_182e9f820 != 0` (H: the MP game-engine global).
  No revert, load or quit path calls it. That supports R1 beyond the H3 analogy: upgrade the tag and add "engine kill path silent in campaign" to R1.
- Receive command type-check (the gate's own `Image.entry`/`type_check` with `unit_kill` removed from DENY) on the live halo1.dll:
  - `unit_kill` = (void, [unit 0x26]);
  - `list_get` = (objlist, [objlist, short]);
  - `players` = (objlist, []).
  `(unit_kill (unit (list_get (players) 0)))` gives 0 errors. `unit_kill_silent` (unit) also exists.
- Protocol:
  - MultiServer `ConnectUpdate` sets `client.tags = args["tags"]`.
  - `Bounce` defaults to the sender's team and includes the sender, so the echo filter is needed and correct.
  - apclientpp `Bounce` needs ROOM_INFO, `ConnectUpdate` needs SOCKET_CONNECTED, and `get_server_time` is anchored at RoomInfo. Design matches.
  - The tag-less window between ConnectSlot and ConnectUpdate is about 1 RTT and harmless (Bounces are not stored).
  - Reconnect re-adds the tag in `OnSlotConnected`. Offline deaths are dropped. No stale replay is possible.
- Option/goldens: the key is emitted only when the option is on, so the existing `test_*_regression` goldens prove "byte-identical" with no change. DL1 must also show `git diff` empty on `*_golden.json`.
- Playtest: two throwaway slots in a local room is consistent with CLAUDE.md "Never ... send an AP `Connect` as a real player's slot" and orchestrator rule 3.

## Major
**M1. Receive gate `NativePlayerStatus()` would call game functions off the game thread.** The design puts it in `EffectsTick` (the worker thread) as "`Validate(onFoot=false)`, read-only" (deathlink.md section 5 table).
- `Validate` (effect_native.cpp:223) calls `N.playerHandle()`, `N.datum()` and `N.object()`. These are halo1.dll functions, not plain reads, and `Validate` has no `__try`.
- Today it runs only inside the HS gateway on the game thread (effect_native.cpp:347/381).
- Called from the worker during a revert or load, it races object/player-table rebuilds. That is a new cross-thread pattern no QA has cleared.
- `fx::Gate.alive/cutscene` are not computed for posts today (effect_queue.h:55-56 "callers leave it true/false"). This is new code, not reuse.

Fix, choose one and write it into the ADR:
- (a) raw SEH-guarded pointer reads only from the worker (globals -> datum -> obj, no game calls), with stale reads accepted because the post re-validates; or
- (b) a game-thread snapshot (player unit, dead bit, cinematic byte) refreshed by the gateway or a game-thread detour, which the worker reads atomically; or
- (c) make the posted HS self-gating, e.g. `(if (> (unit_get_health ...) 0) (unit_kill ...))`, with each added function checked in `deathlink-commands`.

Add a native test for the chosen snapshot logic.

**M2. The probe can break the "real slot" rule by accident.** `tools/shared/ap_deathlink_probe.py` (section 8) is a general AP client that sends `Connect` and `Bounce`, and the design puts no guard in it.
- A DeathLink sent into a friends' room kills real players. A Connect as a real slot is forbidden outright.
- Fix: the tool refuses any host other than loopback (`localhost`, `127.0.0.1`, `::1`) and any slot name without a throwaway prefix (`DLTest`). Add a stdlib test for both refusals plus a REGISTRY.md row, as the orchestrator's shared-tool rule requires.

## Minor
- m1: The `ekf & 0x60` exclusion also drops 0x40. ADR-003/5.6 count 0x40 deaths as real kills (37 lines, all b40), and "0x40 = silent" is unverified (no V tag). Decompile `unit_kill_silent`'s evaluate before coding, or exclude only 0x20 and log 0x40.
- m2: The send path depends on `DetourUnitDeath` (fail-closed swarm install) and on effect natives resolving `playersVar`. If either is missing, DeathLink send is silently dead. Report "deathlink send unavailable" to the launcher console and telemetry.
- m3: `GroupActive("deathless")` does not exist (`m_active` is private to `EffectQueue`). Name it as a new accessor, and confirm the group is cleared on revert or death so a stale Invulnerable does not block.
- m4: Load-screen behaviour is inconsistent. Section 5 says "not in mission = dropped at once", but checklist item 7 expects a kill sent during a load to be "held then dropped". State which happens: is `g_game` None while loading?
- m5: Checklist gaps:
  - item 6 lacks the R2 "in a vehicle" kill;
  - item 4's cutscene step never produces a death, so R5 stays untested (mark it R-open);
  - item 1's "no ConnectUpdate" is not visible to the probe (read the launcher log or the server `/players` tags).
- m6: UT round-trip. `test_regen_matches` asserts `slot == regen.fill_slot_data()`. With the option on, regen lacks `death_link` and `killsanity_version` 2, so the design's "nothing to pass through" breaks the project invariant. Add `death_link` to `PASSTHROUGH_OPTIONS` and a COMBO.
- m7: `killsanity_version` 2 may collide with a concurrent ODST/Reach bump; coordinate it. Alternative: a per-instance `self.required_client_version` (Main.py:265 reads it per world) gives a hard refuse for old launchers on DeathLink seeds only.
- m8: `ConnectUpdate` replaces the whole tag list. Fine while `Connect` is tagless; add a comment so a future tag is not dropped.
- m9: The echo-token text "stop re-arming" is unclear. Specify: one arm per post, and expiry with no death logs `kill not observed` once.
- m10: For #29, add (g): with two launchers on one shared slot (#18 style), each one's death kills the other (the `haloap_id` differs). Intended? Default: yes, as in AP's CommonClient. Add (h): hard-refuse old launchers vs warn (m7).
- m11: Defaults (a)-(f) are sensible. For (b), the DL1 playtest should log every player death with `ekf != 0` so the user sees what "scripted, not sent" actually excludes in CE.
