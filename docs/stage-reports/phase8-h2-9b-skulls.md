# PLAN 8.H2.9b: Halo 2 skulls, generator + apworld + observe-only DLL (executor report)

Inputs: `docs/research/h2-skulls.md`, `docs/stage-reports/phase8-h2-9-skulls-qa.md` (M1, M2, minors), QUESTIONS #16 (Legendary-only = YAML option, off;
separate per-game items; `all` tier mirrors CE). Nothing in the MCC install, no map/DLL opened for writing, no AP Connect, no push.

## What was built
1. **Generator.** `tools/h2/build_skulls.py` (frozen table from the research doc, cross-checked against `missions.json`) -> `data/halo2/skulls.json`
   (15 hidden + 35 engine skulls) -> `gen_apworld_skulls.py` -> apworld `data/halo2_skull_data.py`; `gen_launcher_skulls.py` -> launcher `Data/h2_skull_map.h`
   (`kH2Skulls[15]` by engine id, in the vcxproj, compiled by `test_game_progress.cpp`). Gates `h2-skulls`, `apworld-h2skulls`, `launcher-h2skulls` (`--check`).
   `build_skulls.placements()` re-counts the `ball\head_sp` / `ball\head` weapon placements from the 15 maps (read-only; 15 in total, 03a has 2, 00a none): used by
   `tests/test_h2_skulls.py` when the install is present. IDs: locations `B+21` (`B+22` second Outskirts skull) = 202021..215021, items `92000 + MCC bit`
   named `<Skull> Skull (Halo 2)` (35 items, bit order per Appendix A). Frozen literal tables in `tests/test_h2_skulls.py` and the apworld test. ADR-004 amended (m5).
2. **apworld** (all behind `HALOAP_EXPERIMENTAL`): `h2_skullsanity` (off default / non_scoring / all / inverted, same meaning and pool rules as CE: scoring = not in
   `NON_SCORING`, 17 items; 1.00x = 18), `h2_legendary_skulls` (default off: the 7 Legendary-only checks are simply not created, their items stay in the pool),
   `h2_skulls_required` (default 8, 0..17: with tier `all` a Halo 2 mission's Complete needs that many scoring H2 skull items, CE rule mirrored). Skull locations live in
   their mission's region. slot_data gets `h2_skullsanity` / `h2_legendary_skulls` ONLY when H2 is on, so a CE-only seed's slot_data is untouched. No RNG is drawn by any of it.
   `ce_golden.json` and `test_ce_regression.py` are untouched and pass; the data package only grows. New `test_h2_skulls.py` (28 tests): frozen ids, tier pools,
   Legendary on/off, `all` gating, beatable over 24 H2-only seeds (random final, all tiers) and 20 CE+H2 seeds (accessible from an empty state, not just with everything),
   CE-only carries nothing, RNG equality with/without the new options. `test_halo2.py` updated for the 8 default skull locations.
3. **DLL, observe-only** (`HaloAP_DLL/hooks/h2_observe.cpp`, same lifecycle as the other H2 hooks: only while halo2.dll is loaded, pinned install, clean removal):
   - `skull_claim` 0x6ef410: `ev=skull path=claim n=<engine id> src= code= diff=` after the original.
   - `claim_notify` 0x6bd860 (both callers, the QA M1 fix): `ev=skull path=notify_script|notify_event|notify_unknown n= plr=`; the script/event split is the return
     address vs `skull_claim+0xFB` (0x6ef50b); the event handler is 0x73dd30 (return 0x73de5e). Returns the original's bool unchanged.
   - `skull_apply_opts` 0x38a00 (the M2 question): `ev=skull_apply mask=<MCC mask at settings+0x48> pre=<active engine ids before> act=<after> mode= diff= code=`.
     The active array (0x15f25f0, 35 bytes) is located from the image-relative `movzx` disp32 in `skull_active_query` (not hooked) and read under SEH, never written.
   - Every detour calls the original first and exactly once, writes no game memory, changes no argument/return. Install line gains `claim=` and `skarr=`.
   - Gate `h2-symbols` extended: 4 new unique signatures, `skull_claim -> claim_notify` call at +0xF6, claim_notify has exactly 2 callers, skull_claim 1, skull_apply 1,
     the `cmp ebx,0x22` and `[rcx+0x48]` pins, the array opcode and `.data` placement; baseline rewritten (claimRet 0x6ef50b, skullArray 0x15f25f0). 8 new mutation tests.
     Native tests: `ClassifyClaim`, `ActiveMask`, the message format.
4. **Launcher:** needed no change (every `H2: ` line is already forwarded as an `h2` telemetry line, 2048 byte cap); a native test now pins a skull line. No location
   check is sent for any Halo 2 skull (that is 8.H2.9c). `tools/h2/summarize_telemetry.py` (+ test) folds a session: per-skull claim paths, wrong-mission and
   missing-notify flags, `skull_apply` decode with "mask bits not active after apply" and "stale state" flags, so R1, R2, R3, M1, M2 can be read off one session.
5. **docs/PLAYTEST.md** Halo 2 observe-only session: nine hooks expected, new step 5 (which skulls to pick up, IWHBYD, the MCC menu list and multipliers, what success looks like).

## Decisions / notes for the orchestrator
- The brief says "Delta Halo IWHBYD"; the research and QA put IWHBYD (n 5) in **Outskirts** (03a, Legendary) and Delta Halo has Envy. PLAYTEST says Outskirts.
- Skull locations exist whenever Halo 2 is on (like CE's), regardless of `h2_skullsanity`; the 8 non-Legendary ones by default. They are not sent yet, so an experimental H2 seed
  cannot reach them in the game until 8.H2.9c.
- The `all` tier adds `h2_skulls_required` (not in the brief, needed to mirror CE's rule). Scoring classes are the research's default (`NON_SCORING` minus nothing); R5 may change them.
- Open for 8.H2.9c (all runtime, nothing decided here): the source of check 204021 (claim vs event), whether forcing off needs `skull_set_active(id,0)` (the log shows `pre=`).

## Verification
Gates: see the final line of the session (all PASS recorded in the commit). Mod build and native tests pass; the DLL has not been run in the game (observe build: unverified in the game until the user's session).
