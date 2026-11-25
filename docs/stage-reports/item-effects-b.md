# Item effects, CE phase B build (2026-11-25)

Local build; no game run, no AP connection, nothing written to MCC, no push. Sources: `docs/research/item-effects-phase-b.md`, QA `item-effects-b-research-qa.md` (all conditions), ADR-005 "Phase B".

## Built
- **Gateway** (`HaloAP_DLL/hooks/effect_native.{h,cpp}`, pure logic in `effect_native_logic.h`): detour of the `cheat_spawn_warthog` evaluate, resolved from the HS function table entry (name string, entry, evaluate) and verified
  against two unique signatures (its `call` target = the warthog spawn function, its tail `jmp` = the HS stack pop `0xacbfac`). The detour runs one op, then always calls the pop (M2), never the original (ADR exception note written),
  takes no lock. The worker thread fills a request slot (four states, one execution per request, cancel only before start) and posts `(cheat_spawn_warthog)` (no tag arguments). In flight / deferred / timeout (3 s) are handled in `effects.cpp`
  (`PollNative`, `StartNative`); a deferral re-queues through the existing `Failed()` rules (2 s retry, gap not consumed), 5 hard failures give up with `EFFECT_SKIPPED`; a build with a missing native answers `EFFECT_SKIPPED` once the install pass ran.
- **Items** (ids 81003-81010, append-only): Sniper / Shotgun / Magnum / Rocket Launcher Drop (on the ground 1.5 in front, full ammo, exact-name chain with fallbacks, the dropped name is logged and kept in `NativeLastDropName()`),
  Overshield (`0xb9dc40`, a second one refills to 3.0), Active Camo (`0xad66c4(player, 0, 900)`; a second while one runs waits), Grenade Pack (+2 frag/plasma, cap 4), Ammo Refill (held weapon: `0xb7b44c(w, 1.0)` for batteries, `0xb76ce4` clamped to the tag
  maxima, then both pairs `+0x286/+0x28A` copied from `+0x288/+0x28C`, then `0xc0a50c`; magazine count read first). **Shields Down** (81101, same id/name) is now native: shield 0, stun ticks `P+0xC0 = 150`, flags `&= ~0x1010`, then the engine's own `0xb9db90`.
- **Sound cue:** `0xb32f00(tag, -1, 1.0)` once per applied effect, `pickup_health` (trap: `shield_depleted`), tag found by name inside class `snd!` through the engine's tag iterator, own SEH. **hud text: not built** (QA B1 NO-GO).
- **Validation (M3):** cutscene flag, player, player datum, unit, `0xb389a4(unit, 3)`, object type = biped, not dead, not attached to a parent (drops / ammo / grenades). Reads and writes under SEH. Weapon tags only by name+class; nothing written into tag data.
- **Patterns:** 19 signatures (all unique in halo1.dll, `hook-patterns` gate) + two RIP-relative globals (players datum array, cutscene state) derived from them, no hard-coded RVA. Missing pattern: that op is disabled with a log line (drops need 10 natives, ammo 4, overshield 1, camo 1; grenades and Shields Down none);
  a missing core signature or gateway disables all native items.
- **Gate `effect-natives`** (`tools/h1/check_effect_natives.py`, baseline `data/h1/effect_natives.json`): reads the kPat* strings from the C++, checks uniqueness, the RIP loads (+ the `C6 40 0A 01` store that proves the cutscene byte), the gateway entry and body, pins 23 resolved values.
  `effect-commands` now accepts `native:<op>` rows (op must be in `kOpNames`, one-shot), baseline regenerated (`object_set_shield` no longer used).
- **apworld:** 8 items added to the generated pool as `filler` (weights sniper/shotgun/rocket 1, magnum/overshield/camo 2, ammo/grenades 3); Shields Down unchanged; option text updated (it still named the retired gravity/slow-motion traps).
- **Tests:** native `test_effect_native.cpp` (125 checks: op names vs table, slot state machine, chains and map coverage, numbers, native rows in the queue), `test_effects.cpp` accepts native rows (359); Python `test_effect_ids_agree.py` (native rows, ops table both ways, gate on native rows);
  apworld `test_effects.py` (frozen ids, rarer power weapons, all generated, off = none).

## ce_golden
Only the 18 `effects_*` cases (3 cases x 6 seeds) were re-captured, with a script that loads the file, regenerates those keys and rewrites it (round-trip of the untouched file is byte-identical first). Result: `effects_on` and `effects_good_only_kills` changed (items, placement, probes: the pool has 8 more item names);
`effects_traps_only` changed only in `slot` (the earlier `goal_mode` / `goal_game` keys, which the regression test ignores). **The other 78 cases are unchanged** (compared with the committed file before / after: 0 differences, datapackage and header identical). `test_ce_regression` passes.

## Skipped / next
Live Grenade (81103), Plasma Pistol Swap (81102), Disarmed (81106), Skull Trap (81107); hud message text; the weapon clone spike; pause hold; seated handling for overshield / camo / shields down; flashes `0xad61a4` / `0xad6258` (signatures are not unique in the first 40 bytes: need a longer one).

## Risks (all R, need the game)
1. Gateway thread and re-entrancy (logged ids), and the first run of `0xb1b950` detour while the engine evaluates `HS:` lines: the post must reach the detour (otherwise the items time out after 3 s and retry).
2. Field offsets come from the research tables (type +0x70, flags +0xC2, parent +0xD8, stun +0xC0, held weapon +0x2D5/+0x2D8, grenades +0x2FC): a wrong one makes ops defer forever ("player unit is not a biped") or write a wrong byte. The parent field +0xD8 is derived here from 0xb37de0 (`&DAT_d8` fallback), not from the research.
3. Drop placement: the buffer position offsets (+0x1C/+0x20/+0x24) and orientation defaults come from 0xb21e84; heading uses the unit's forward vector directly (the engine cheat's `atan2f(x, y)` argument order looked mirrored, m4).
4. Ammo: energy battery write (`P+0x208`) and the `+0x2EC` flag meaning are H; the iterator init (`+0xC = -1`, `+0x10 = class`) is copied from two engine callers.
5. Not held while paused; effects during a vehicle ride (overshield / camo / shields down) apply to the biped.
