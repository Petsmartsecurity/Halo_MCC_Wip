# PLAN 8.FX F3b: Halo 2 timed-skull cells (T2, Opus QA next)

Spec: ADR-006 6 (+ F3b amendment), `docs/research/timed-skulls.md`, QA `phase8-fx-F2a-qa.md` (M1-M4, m1, m7), CE mirror `phase8-fx-F2b*.md`.

## Finding that changes the brief (read first)
- `skull_apply_opts` 0x38a00 takes ONE argument (`settings*`, Ghidra) but is NOT a per-mission apply in H2: session telemetry
  (`dist/HaloAP-release/haloap_telemetry_20261128-173415.jsonl`, `dist/HaloAP-playtest/...20261125-222739.jsonl`) has exactly one
  `ev=skull_apply` (mask=0, mode=-1) BEFORE the first `game_start`, and none at any mission start, restart or later mission. A gate on
  0x38a00 alone would never fire after the arm, so every skull item would wait forever.
- MCC's per-selection route is `SetActiveSkulls` 0x523a0 (skull_reset, set each listed id, sync; Ghidra: reached only from 0x5c2f0). It takes
  two register args (`rdx` = list ref; `rcx`, `r8`, `r9` unused) and returns nothing; the detour passes both on. Its timing against
  `game_start` is unknown (R).
- Therefore the gate (`h2_skull_live.*`): armed by a campaign `game_start` (main menu disarms), "seen" after an apply of EITHER function
  after the arm (an apply in flight holds it shut), plus one fallback: `StartSettled` = armed and 5 s passed; the queue itself waits 8 s, so the effective rule is "8 s after the load, no apply in flight". The
  fallback is a deviation from "prior only after the apply": it is what keeps the feature alive if SetActiveSkulls lands before the arm.

## Built
- Pure: `SkullBookT<N>` (`SkullBook` = CE 0x20, `H2SkullBook` = 0x23), `kH2Skulls` (same names/globals, H2 ids), `ParseSkullCommandFor`,
  `StartGate::Armed`, `StartSettled`. CE call sites, rows and behaviour unchanged.
- `h2_skull_live.{h,cpp}`: `H2SkullMem` (identity re-checked before each write, first-write log), gate, publish/forget. Array = the
  anchor already pinned from `skull_active_query` (+ a VirtualQuery writable check); no new array signature.
- `h2_observe.cpp`: new observer hook `set_active_skulls` (signature `kSetSkullsPattern`, 0x523a0, post-observer, `ev=skull_set pre/act`);
  both apply detours bracket the original; `DetourGameStart` arms the gate; `ClearAnchors` forgets it BEFORE the next module's hooks
  exist (install-order lesson 2026-11-29). Unload: identity 0 first, records dropped, nothing written.
- `effects.cpp`: one `HandleSkull` template for both games; H2 skull commands never post and skip the post budget; H2 mission load/end
  restores, `EffectsOnH2Gone` drops. Co-op hold / revert undo come from the queue gate as for other H2 cells.
- Cells 81012, 81014, 81108, 81109, 81110, 81112 (H2) + `EFFECT_SUPPORT` "H2" for exactly those. No 81111.
- Gates: `h2-effect-commands` also checks every `kH2Skulls` row against halo2.dll's `debug_ice_cream_flavor_status_<name>` global (storage =
  array + id, array == the hook-symbols pin 0x15f25f0, in .data), undo/group rules; baseline gained `@skull_*`. `hook-symbols`: new
  signature + caller count + enum order (`h2_symbols.json` +`kSetSkullsPattern` 0x523a0).
- Tests: `test_skull_live.cpp` (H2 parse/table/book/gate/queue), `test_effects.cpp`, `test_h2_effect_commands.py`, apworld support tests.

## Not verified (R) / residual
- Write from the worker thread is unseen in game; the SetActiveSkulls-vs-game_start order; Famine/Catch/Bandana H2 effects; a Read racing a
  SetActiveSkulls on a second call (reset-then-set window, microseconds).

## H2 playtest checks (you run them)
1. Mission start: console shows `[h2-skull] array ...`; telemetry `ev=skull_set` lines: before or after `ev=game_start`? Note `armed=`.
2. Apply 81012 (Infinite Ammo) in a solo mission: `[effects] applied`, `[h2-skull] first write` (applies since start, ms armed), no reload need.
3. Each of Grunt Birthday Party, Famine (new weapon), Black Eye, Catch, Blind (HUD gone): visible in the window, gone at expiry.
4. Owned: start with Blind on in the MCC skull menu, apply Blind trap: log "already on", stays on after expiry.
5. Quit / complete / Restart Mission with a skull running: `Halo 2 skull(s) restored`, none in the next start; revert: skull ends early.
6. Co-op: items held (`held: Halo 2 co-op`). Skull pickup still gives one `LOCATION_CHECKED`; score screen unchanged.

## QA fixes (phase8-fx-F3b-qa.md, GO-with-fixes; m1-m7)
- m1: ownership also from MCC's saved skull mask: new anchor `kSettingsPattern` (0x39ce0, its `lea rbx,[blob]` = 0x1a840a0, memcpy size pinned; gate hook-symbols, baseline +2 keys), mask = blob+0x48; `kH2SkullBits` (id -> bit, tied to `skulls.json` by a test); `SkullBookT` asks an optional `Mem::MaskOwns`: Owned in Apply (even before the start gate), Dropped (no write) in Undo.
- m2: `InflightCounter` + RAII `Guard` (`H2SkullApplyScope` in the detours), plus a 10 s stale limit so a stuck count cannot hold the gate. m3: comments / ADR amendment corrected. m4: `AvailFor` = NotYet for 30 s after the first Commit before Unsupported. m5: `InstanceCounter` (bumped per publish, zeroed per observed unload); every read / write / mask check compares the snapshot right before the access, so a same-base reload never passes. m6: `ce_symbols.json` reorder reverted. m7: the CE gate counts CE skull rows only.
- Tests: `test_skull_live.cpp` (mask ownership, guard incl. exception, stale, grace, same-base reload), `test_h2_effect_commands.py` (mask bits vs catalog).
- Playtest check 1 repeated WITH a skull selected in MCC (mask != 0): `ev=skull_set` / `skull_apply` `mask=` nonzero, their order against `game_start`, then apply the same skull's trap: log "already on" (or the saved-mask owned path), stays on after expiry.

## Playtest results (user, 2026-12-01, solo, Cairo Station)
- All solo checks passed (user): mission signal, Medkit, Invulnerable, Shields Down (`begin` accepted), Moon Gravity, all six skulls,
  owned skull (MCC menu skulls loaded: skull_apply mask=10), death revert, return to the MCC menu and start again.
- Save and Quit 9 s into Invulnerable (halo2.dll reattach at t=399 s), Resume at t=724 s: damage works again, so the deferred
  `object_can_take_damage` (F3a QA M1) was posted. Exit cleanup: MCC folder back to the original bink2w64.dll, no mod files left.
- Log: telemetry `haloap_telemetry_20261201-222852.jsonl`; solo reads `sim=257 coop=0`, menu `sim=1`.
- Open: the co-op check (two machines): every effect must be held on both; then the user decides how co-op effects work.
