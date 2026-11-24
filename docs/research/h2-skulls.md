# Halo 2 (MCC) skulls: what exists, how a pickup is detected, how skulls are forced on/off, and a design (PLAN 8.H2.9)

Binary: `halo2/halo2.dll` (build in `data/build_fingerprint.json`), image base 0x180000000, all addresses are RVAs. Maps: the 15 campaign
`h2_maps_win64_dx11/*.map`. Ghidra 12.2 project `re-projects/halo2` (`-noanalysis -readOnly` queries only), `tools/h2/maplib.py` +
`tools/h2/build_missions.py` `Scenario` (read-only). No game process, no write to the install, no network, no fork code touched.
Tags: **V** = verified in file bytes / decompile (the query is named), **H** = inferred (evidence named), **R** = needs the running game.
Names like `skull_claim` are ours (the DLL is stripped).

## QA corrections (8.H2.9 QA, folded in by 8.H2.9b; these win over the text below)
- **M1.** `skull_claim` is NOT the only unlock path. `claim_notify` 0x6bd860 has two callers: `skull_claim` (call at +0xF6, return 0x6ef50b) and the event handler
  0x73dd30 (call at 0x73de59, return 0x73de5e), which unlocks IWHBYD (n 5) when the `head`/`head_sp` object at the 03a `key` position appears. The observe-only DLL hooks
  `skull_claim` AND `claim_notify` and tells them apart by return address (`path=claim`, `notify_script`, `notify_event`). Whether `skull_claim(5)` still fires, and
  whether the event is pickup or spawn, is R: the 8.H2.9c source for check 204021 is decided from the user's session.
- **M2.** Forcing a skull OFF needs `skull_set_active(id, 0)` after the original 0x38a00; the mask alone only ever sets bits. The observe build logs the active array
  before and after 0x38a00 (`skull_apply pre=/act=`) so the stale-state question is answered by telemetry first.
- m1: 0x38a00's caller 0x39ce0 has two entry points (0x3ad70, 0x53e90). m3: the allowed-mask refusal is multiplayer-only (`opts+8 == 2`); R3 downgraded to H.

## 0. Summary
1. **15 hidden skulls, one per mission except The Heretic (The Armory 1, Cairo 1, Outskirts 2, Metropolis 1, ... Great Journey 1).** They are not
   objects named "skull": each is a `weapon` placement of `objects\weapons\multiplayer\ball\head_sp` (07a Gravemind: `ball\head`) created by a
   scenario script (V). 7 of the 15 need Legendary (V), 8 are claimable on any difficulty (V: no difficulty test in their scripts).
2. **Pickup** = the script sees a player holding the skull weapon and calls the hs function `ice_cream_flavor_stock(n)`, n = 0..14. In
   halo2.dll that is evaluator 0x78b630 -> `skull_claim` **0x6ef410** `void (int n)` (V: its only caller). It shows the HUD message and hands the
   claim to the MCC host (profile/unlock; see 3.3). **n is also the engine skull id** (V by two independent tables), so `n` identifies the skull.
3. **Detect** by detouring `skull_claim` 0x6ef410 (unique 48-byte signature, section 7). **Force on/off**: the MCC skull bitmask (`u64` at
   `settings+0x48`, same bit layout as CE: V for all 22 CE constants) is applied to the engine at level start by `skull_apply_opts` **0x38a00**
   (only caller 0x39ce0, the engine "start level" slot) and by `skull_set_active` **0x6ef3c0** `(id, value)`; detour 0x38a00 to rewrite the mask.
4. **Design** (section 5): locations `B+21` (+22 for Outskirts), B = 200000+1000n (ADR-004), 15 IDs; items `92000 + MCC bit index`; the CE
   skullsanity tiers carry over as `h2_skullsanity`. Open: Legendary-only checks, shared vs per-game items, H2 scoring classes, section 6.

## 1. Which skulls exist, where, and how each is placed (V)
Source: scenario Weapons block (scnr+0x90, 0x54 B) filtered on palette tag `ball\head_sp` / `ball\head`; object-name table (scnr+0x48, 0x24 B);
scripts decoded with `build_missions.Scenario.scripts()` (hs node tree, scnr+0x1B8/0x238). Positions are world units; "Not Automatically" =
placement flag 0x1, so the script creates the object. Nothing in the 15 maps carries a tag, object name or script string called "skull"
(searched: tag names, object names, script names, script string data: only the Oddball model's `skull` marker and unrelated sounds/shaders).

| n (=engine id) | MCC skull (bit) | Mission (ADR-004 n, map) | Placed object, scenario weapon index | Position (x,y,z) | Creating script (type) | Condition before the skull appears |
|---|---|---|---|---|---|---|
| 14 | That's Just... Wrong (32) | The Armory (2, 01a) | `cookiesncream` #0 | 44.5, -35.7, 7.5 | `icecream` (startup) | **Legendary** and global `mark_ice_cream` (set by script `prompt_elevator_plr`) |
| 3 | Thunderstorm (34) | Cairo Station (3, 01b) | `yorick` #91 | 28.1, -47.3, 7.2 | `ice_cream_check` (dormant) | **Legendary** |
| 5 | IWHBYD (19, name H) | Outskirts (4, 03a) | `key` #41 (flags 0x101) | -528.0, -608.3, 3.5 | `e5b_main` creates it, claim in `e5b_inf0_main` (dormant) | **Legendary** (`e5b_main` tests `difficulty_legendary`) |
| 6 | Blind (4) | Outskirts (4, 03a) | `e1_ghost_key` #42 | -597.6, -624.9, 3.6 | `e1_key` (dormant) | none; player must hold it inside volume `tv_e1_ghost_key` |
| 9 | Catch (7) | Metropolis (5, 03b) | `key` #22 | 241.8, 201.5, -0.2 | `e18_key` (dormant) | **Legendary** |
| 1 | Grunt Birthday Party (16) | The Arbiter (6, 04a) | `bday_cake` #85 | -15.8, 0.2, -77.7 | `grunt_birthday_party` (dormant) | player enters `vol_grunt_bday` |
| 4 | Famine (11) | The Oracle (7, 04b) | `famine` #54 | 5.8, 66.9, 22.0 | `famine_flavor` (dormant) | player enters `vol_famine_01/02` |
| 0 | Envy (9) | Delta Halo (8, 05a) | `envy` #32 | -36.8, -306.8, 26.7 | `arbiter_envy` (dormant) | player enters `vol_arbiter_envy` |
| 2 | Assassins (1) | Regret (9, 05b) | `assassins` #52 (flags 0, 100 rounds) | 148.5, -12.7, 20.8 | `assassin_ice_cream` (dormant) | `vol_assassins` test (all players outside) |
| 12 | Mythic (23) | Sacred Icon (10, 06a) | `ice_cream_head` #97 | -216.0, 63.3, -9.1 | `ice_cream_mythic` (dormant) | none in script |
| 10 | Sputnik (29) | Quarantine Zone (11, 06b) | `ice_cream_head` #18 | -166.7, -31.2, -190.5 | `ice_cream_superman` (dormant) | none in script |
| 13 | Anger (0) | Gravemind (12, 07a) | `ice_cream_head` #0 (weapon `ball\head`, flags 0x121) | -152.5, -204.9, -1.6 | `ice_cream_angry` (dormant) | player enters `tv_ice_cream` |
| 7 | Ghost (15) | Uprising (13, 08a) | `key` #33 | 218.5, 27.6, 15.8 | `e10_key` (dormant) | **Legendary** |
| 11 | Iron (18) | High Charity (14, 07b) | `key` #26 | 416.1, -48.5, 135.1 | `e10_key` (dormant) | **Legendary** |
| 8 | Black Eye (3) | The Great Journey (15, 08b) | `key` #2 | -49.4, 218.4, 74.0 | `e11_key` (dormant) | **Legendary** |

Evidence per claim (queries, all V):
- **Placements**: `scav`-style walk of scnr+0x90 with palette scnr+0x98 (tag ids resolved through `H2Map.tags`): 14 `head_sp` + 1 `head`, none in 00a. 
- **Scripts**: every one of the 15 scripts is `(sleep_until (or (unit_has_weapon (unit player0) ball\head_sp.weapon) (unit_has_weapon (unit player1) ...)))`
  followed by `(ice_cream_flavor_stock n)`; 03a has two claim scripts (n 5 and 6), the other 13 maps one each. The 15 n values are exactly 0..14 once.
- **Difficulty**: `difficulty_legendary` is the static script `(= (game_difficulty_get) legendary)`; it appears in the scripts of n 14, 3, 5, 9, 11, 7, 8
  (decoded through the script-call nodes of each claim script). The 8 others reference no difficulty, only volumes. `Not On Easy/Normal/Hard` placement
  bits are 0 for all 15. Co-op does not gate any (only the Cairo "megg" Easter egg tests `game_is_cooperative`).
- **Name of n 5** is H: it is the only original Halo 2 skull not named by another source; MCC bit 19 sits between Iron (18) and Malfunction (21) in the
  alphabetical bit order (section 4.2) and the placement name is only `key`.
- Unrelated finding (H): all 13 mission maps (not 00a, 01a) also contain `sh_<map>_<bsp>_<n>` "Scavenger Hunt Objects" (scnr+0x288): 65 crates of
  `objects\characters\ambient_life\reach_moa\reach_moa` (a "Moa statue" with a detonation effect). Not skulls and not terminals (terminals come from
  `halo2/terminals/*.xml`, 15 episodes); what MCC does with them is U. Counts per map: 01b 5, 03a 6, 03b 5, 04a 5, 04b 4, 05a 5, 05b 6, 06a 6,
  06b 4, 07a 6, 07b 4, 08a 4, 08b 5.

## 2. How a pickup becomes a claim, and what MCC tracks (V unless marked)
```
hs script (per table above)  ->  ice_cream_flavor_stock(n)           script table row 0xb316d8, eval 0x78b630
  0x78b630  void(ctx, int n): p = args(); if p: skull_claim(*p); return void           (QD 78b630)
  skull_claim 0x6ef410  void(uint n):  if n < 0xf:
        0x8239f0()                         clear the per-player HUD skull slots
        for player 0..3 (0x6a4390(i)): 0x824690(i, stringid table[0xb182c0 + 4n])   "skull found" HUD message (stringids 0x10000705..0x1100070e)
        0x6d7e50(...), 0x6b9060(scenario +0x118 hud hook, ...)                        UI/audio cues (H)
        if n != 5: for each local player 0x6bd860(player, n)                          (V: `if (param_1 != 5)` guards the loop; n 5 = IWHBYD)
  claim_notify 0x6bd860  (player, n): host = 0x385f0(); sub = host->vtbl[+0x50]();      host interface object (same one as h2-base-hooks 2.x)
        xuid = decimal wstring of the player's id (0x85f9f0), difficulty = byte [0x6a6500()+0x2be]
        host_skull_id = switch(n) {0:9, 1:16, 2:1, 3:34, 4:11, 5:19, 6:4, 7:15, 8:3, 9:7, 10:29, 11:18, 12:23, 13:0, 14:32}
        sub->vtbl[+0x368](sub, xuid, sub->vtbl[+0x498](), L"Halo2", host_skull_id, difficulty)       <- MCC is told "skull X claimed"
```
- The `host_skull_id` switch values are the MCC global skull bit indices (section 4.2): n 0 -> 9 (Envy) ... n 13 -> 0 (Anger). The same (xuid, ..., game,
  skull, difficulty) host call is how MCC records the unlock in the player's profile (H: the host method itself was not decompiled; it lives in the
  MCC exe). **Claim n = 5 (IWHBYD) does not notify the host** (V, see the guard above). Consequence:
  the AP check for IWHBYD must come from `skull_claim` itself, not from the host call (the design hooks `skull_claim`, so it is unaffected).
- `skull_claim` is called from nowhere else (QX 6ef410: one real caller 0x78b630; the other hits are `.pdata`/unwind data). So hooking it sees every
  pickup of every one of the 15 skulls, and nothing else.
- `ice_cream_flavor_available(n)` (row 0xb31738, eval 0x78b660) -> `skull_active_query` 0x6eef70(id) reads the **active** flag, not "claimed".
  hs only uses it once (Cairo `megg_check`, id 3 = Thunderstorm).
- The claim does **not** write the active-skull state (V: `skull_claim` calls no `skull_set_active`). Picking up a skull does not turn it on; it only
  tells MCC to unlock it in the skull menu. That is the same split CE has (OnSkullClaimed -> unlock), so "skull item" = unlock stays meaningful.

Where the claim is **not** tracked in the scenario: no global or achievement write in hs; `achievement-flags` in halo2.dll (0xb55fc0) is the
multiplayer variant achievement field, unrelated (V string + xrefs only to the variant code 0x8909f0/0x891250, not read further).

## 3. Detection hook (analog of CE's `OnSkullClaimed`)
CE hooks the SSL registration of `OnSkullClaimed`. Halo 2 has no such string (halo2.dll 0xb55110 `skull-flags` and `SetActiveSkulls` are the only skull
names; V string scan). The equivalent is `skull_claim`:
- Target: `skull_claim` RVA **0x6ef410**, `void (int n)`, RCX = n, `__fastcall`, size 277, one caller. Prologue `40 56 48 83 EC 50 48 63 F1 83 FE 0E 0F 87 ..`
  (`cmp esi,0xe; ja`, i.e. `n >= 15` returns). Signature in section 7 (unique, V by `tools/shared/sigscan.py`).
- Detour behaviour mirroring `skull_hook.cpp DetourOnSkullClaimed`: read `n`, if `0 <= n <= 14` look up `kH2SkullToLocation[n]` and `SendAsync("LOCATION_CHECKED: <id>")`,
  then call the original unchanged. No game-memory reads at all (n is a register), so no `__try` is needed. Idempotent on the AP side (resend is fine).
- Thread (R): the call comes from the hs interpreter on the game thread `h2a2_main` (H, like the other H2 hooks); `SendAsync` is already thread-safe.
- Not caught: a skull picked up in a Legendary-only mission on a lower difficulty (never appears), and claims made through a **save-game revert**
  that rewinds past a pickup (R: whether the script re-runs; AP check stays sent once).
- Second, redundant source (H, optional): `claim_notify` 0x6bd860 `(player, n)` carries `host_skull_id`; not needed.

## 4. Toggling skulls (V unless marked)
### 4.1 Where the engine's skull state lives
- `skull_active[35]` byte array at RVA **0x15f25f0** indexed by engine skull id 0..34 (35 ids; 0x23). Read by `skull_active_query` 0x6eef70 (`id < 0x23`,
  result also gated by the allowed-skull mask below and per-skull records at 0x15f2630) which 53 gameplay functions call (AI, damage, vehicles, HUD).
- Writers (QX 15f25f0): `skull_set_active` **0x6ef3c0** `(ulonglong id, char value)` (the only per-id writer; ignores `id >= 0x23`), `skull_reset` 0x6efc80
  (zeroes the array, then fires per-skull change callbacks), and 0x6ef3c0 is called by 0x38a00, 0x523a0 and 0x68fd00 only.
- `allowed_skull_mask` u64 at RVA **0xdfc898** = 0x15db0542 (engine ids {1,6,8,10,16,17,19,20,22,23,24,26,28}); `skull_set_active(id,1)` refuses a skull whose bit is clear **only if**
  `0x6a6c60() && 0x6a63b0()` (both true) at that moment. What those two predicates are is unknown (H: multiplayer/game-variant mode; if they were true in the
  campaign, vanilla could not turn on most skulls). R: confirm that in a campaign start, `skull_set_active(id,1)` for e.g. Iron (11, not in the mask) does stick.
- Three callers of `skull_set_active`:
  1. **0x38a00** `skull_apply_opts(settings*)`: for each set bit of `*(u64*)(settings+0x48)` calls `skull_set_active(engine_id, 1)` (table in 4.2). Its single
     caller is **0x39ce0**, which `memcpy`s the 0x2bf30-byte MCC settings blob to 0x1a840a0 (this is inner engine slot 2: "start level", same function that
     creates thread `h2a2_main`, h2-base-hooks 3.2) and then calls 0x38a00(&blob). So **the MCC skull selection enters the engine here, once per level start** (H: per
     started level; R: whether MCC's next-mission chain re-enters slot 2 or keeps the engine).
  2. **0x523a0** (called by 0x5c2f0): the Saber layer's `HaloMng.SetActiveSkulls(list<int>)` (name string at 0xbe2cd0, registered by 0x55080 with thunks 0x4e5d0/0x548b0):
     `skull_reset()`, then `skull_set_active(id,1)` for each list element, then 0x6ef960. H2A-graphics scripts can therefore also set skulls.
  3. **0x68fd00**: 13 fixed calls keyed on `game_variant+0xe0` bits (the multiplayer variant skull options, also in `goof.xml` "Skulls" 0x70..0x7E).
  `0x6a63b0` precedes: all three are skipped unless the engine is in the matching mode. Multiplayer is out of scope.
- Ownership of mission scope: skulls are session state; `skull_reset` and the array are cleared on `SetActiveSkulls` and engine teardown (R: confirm that a
  checkpoint revert / restart does not re-run 0x38a00 and leaves the array alone).

### 4.2 Mask bit <-> engine id <-> name (the MCC global skull bitmask is shared by all games)
`skull_apply_opts` maps bit -> engine id (decompile of 0x38a00, 35 `if ((mask >> b) & 1) skull_set_active(id,1)`); the full table is Appendix A. The 22 mask
constants of `mcc-ap/HaloAP_DLL/hooks/skull_hook.cpp` (kBitAnger 0x1 ... kBitAcrophobia 0x2000000000) all appear in it **with the same bit** (V, checked one by
one; Tough Luck bit 36 is absent, i.e. it is not an H2 skull, and Cowbell 8 / Tilt 35 are absent too). The skull UI hook in `mission_select_block.cpp` uses the
same index (`1ULL << widget+0x1C8`, ids <= 37). The 38 bit names are the alphabetical order of the skull names (Anger 0, Assassins 1, Bandana 2, Black Eye 3, Blind 4,
Bonded Pair 5, Boom 6, Catch 7, Cowbell 8, Envy 9, Eye Patch 10, ..., Thunderstorm 34, Tilt 35, Tough Luck 36, Acrophobia 37 appended): V for the 22 bits the CE
constants name and for 9 bits fixed by the placement names above (Envy 9, GBP 16, Assassins 1, Thunderstorm 34, Famine 11, Catch 7, Sputnik 29, Mythic 23, Anger 0),
**H** for the other 11 (IWHBYD 19, Jacked 20, Masterblaster 22, Prophet BP 25, Scarab 27, SO...ANGRY... 28, Streaking 30, Swarm 31, They Come Back 33, Feather 12, Bonded Pair 5).
The H2 multiplayer variant list (`goof.xml` Skulls: Envy, GBP, Famine, Blind, Black Eye, Sputnik, Boom, Eye Patch, Foreign, Grunt Funeral, Recession, Malfunction,
Streaking, Scarab, Feather) agrees with the engine ids 0x68fd00 sets (1, 6, 8, 10, 16, 17, 19: V two sources).
`claim n == engine id` for n 0..14 (the 15 originals): V because `host_skull_id(n)` (0x6bd860) -> bit -> engine id (0x38a00) returns n for every n (Appendix A).

### 4.3 What the mod can do (proposal, nothing built)
- **T1, reuse CE's path**: `ApplyForcedSkulls()` rewrites MCC's own skull bitmask (pointer chain from the manager allocation, `ResolveSkullBitmask`) while NOT in a
  mission. `dllmain.cpp:512` currently skips it while halo2.dll is loaded (QA 8.H2.7b M1). It works for H2 only if MCC feeds that same u64 into the settings blob at
  `+0x48` when it starts a Halo 2 level: bit layout agreement is V, the data flow is **R**.
- **T2, deterministic (recommended)**: detour `skull_apply_opts` 0x38a00: before the original, rewrite `*(u64*)(rcx+0x48)`: `m = (m | forcedOn) & ~forcedOff` where the masks
  come from the SKULLSANITY tier minus `unlockedMask` (exactly the CE arithmetic in `ApplyForcedSkulls`). Runs on the game thread right before use, needs no MCC
  pointer chain and no "in mission" flag. Reads one pointer-sized field: validate `rcx != 0`, wrap in `__try`.
- **T3, belt and braces**: detour `skull_set_active` 0x6ef3c0 and force `value = 0` for a forced-off engine id (covers `SetActiveSkulls` 0x523a0 and a revert that
  re-applies). Forced-ON still needs T2 (or a post-apply call to `skull_set_active(id,1)`), because a caller that never mentions the skull cannot be filtered.
- Mid-mission toggling (an item arriving in the mission): possible by writing `skull_active[id]` through `skull_set_active`, but CE does not do it either (forced masks
  are only applied outside missions, and "unlock" only lifts the lock for the next start). Keep that rule; R if wanted.
- The MCC skull **menu** lock (`mission_select_block.cpp` `DetourSkullSetEnabled`) is keyed by bit index and needs the Halo 2 skull list to use the same widget (R).

## 5. Design mirroring CE skullsanity (nothing implemented; append-only)
### 5.1 Location IDs (ADR-004 scheme: B = 200000 + 1000n, skull block B+20+i, like CE `SKULL_LOCATION_OFFSET = 20`)
Frozen, ordered by engine id inside a mission. Names follow CE: `"<Mission> - <Skull> Skull"` (generated like `H2_CHAPTERS`).
| ID | Name | n (hook table) | | ID | Name | n |
|---|---|---|---|---|---|---|
| 202021 | The Armory - That's Just... Wrong Skull | 14 | | 210021 | Sacred Icon - Mythic Skull | 12 |
| 203021 | Cairo Station - Thunderstorm Skull | 3 | | 211021 | Quarantine Zone - Sputnik Skull | 10 |
| 204021 | Outskirts - IWHBYD Skull | 5 | | 212021 | Gravemind - Anger Skull | 13 |
| 204022 | Outskirts - Blind Skull | 6 | | 213021 | Uprising - Ghost Skull | 7 |
| 205021 | Metropolis - Catch Skull | 9 | | 214021 | High Charity - Iron Skull | 11 |
| 206021 | The Arbiter - Grunt Birthday Party Skull | 1 | | 215021 | The Great Journey - Black Eye Skull | 8 |
| 207021 | The Oracle - Famine Skull | 4 | | 209021 | Regret - Assassins Skull | 2 |
| 208021 | Delta Halo - Envy Skull | 0 | | | | |
Collision check: chapters use B+11..B+19 (MAX_K 9), completes B, skulls B+21/B+22; max 215022 < 216000. The DLL table is `kH2SkullToLocation[15]` indexed by n:
`{208021, 206021, 209021, 203021, 207021, 204021, 204022, 213021, 215021, 205021, 211021, 214021, 210021, 212021, 202021}`. Generator (8.H2.9b): `tools/h2/build_skulls.py`
-> `data/halo2/skulls.json` (+ a literal frozen id->name table in a test, as for chapters, LESSONS 2026-11-22) -> apworld `H2_SKULLS`.
Region: each skull location lives in its mission's region (so it needs that mission's Access item), the goal mission's included (like chapters).
Legendary-only (7): That's Just Wrong, Thunderstorm, IWHBYD, Catch, Ghost, Iron, Black Eye. CE has Legendary-only skulls too and keeps them as plain locations;
see Q1.

### 5.2 Items (the "skull disabler" side)
- CE: item `<Skull> Skull` id `90000 + index+1` over 23 CE names (`items.py`), launcher index into `kDisablerBits` (23 entries). H2 needs 12 more names (Assassins, Envy, IWHBYD,
  Jacked, Masterblaster, Prophet BP, Scarab, SO...ANGRY..., Streaking, Swarm, They Come Back, Feather, Bonded Pair) and `Foreign` is missing from `skulls.py _H2A` although the engine has
  it (engine 19); the catalog must be settled from the engine list in Appendix A (R for what the MCC H2 menu shows).
- **Proposal: H2 skull item id = `92000 + MCC bit index`** (92000..92037, append-only; the bit index is the host skull id, so the DLL needs no index table and the launcher
  forwards `ITEM_RECIVED: 92000+b` -> `1ULL<<b`). Name `"<Skull> Skull (Halo 2)"` so a CE+H2 seed has distinct items with distinct logic (CE keeps `"<Skull> Skull"`).
  Alternative (Q2): share one item per skull name across games (the MCC mask is shared, so "Iron Skull" would unlock Iron in both).
- Pool/tier rules as CE: `h2_skullsanity` off / non_scoring / all / inverted with the same four meanings (non_scoring: non-scoring skulls forced off until received; all:
  scoring forced ON, non-scoring forced off, item lifts the lock; inverted: everything forced off until received). Forced set = the H2-valid bits only (the 35 of
  Appendix A), `unlockedMask` shared. The DLL's `SetSkullsanityTier` gets a second tier value for the loaded game (T2 reads the tier of the **loaded** game; CE keeps its own).
- Scoring classes: the apworld has `NON_SCORING` (frozenset) and `_H2ANS = []`; for H2 start from `NON_SCORING` intersected with the 35 engine skulls: of the 15 hidden ones
  Envy, Ghost, GBP, IWHBYD, Sputnik are 1.00x and the other 10 score. R: MCC's real multipliers for Halo 2 (the skull menu shows them); until read, that list is a default.
- `slot_data`: add `h2_skullsanity` (int) and `h2_skull_checks` (see below); keep `skullsanity` (CE) exactly as today so CE-only seeds stay byte-identical (LESSONS 2026-11-24).
- Option for the checks (mirrors "never drop anything players expect"): `h2_skull_checks` = `all` (15) / `non_legendary` (8, the ones claimable on any difficulty) / `off`.
  Default per Q1.
- Logic: with `all` tier CE requires `skulls_required` disabled scoring skulls before a mission completes; H2 analogue `h2_skulls_required` over the 10 scoring hidden + other
  scoring H2 items (range limited to the pool). A Legendary-only check must never hold progression unless the player says they play Legendary (same reasoning as kill milestones:
  `LocationProgressType.EXCLUDED` for those 7 unless `h2_skull_checks: all` and a `legendary` flag, Q1).

### 5.3 Launcher/DLL work items (for 8.H2.9b, not done here)
1. `h2_skulls.cpp` (own file, scans halo2.dll only, per ADR-004 decision 6): hooks `skull_claim` (detect) and `skull_apply_opts` + `skull_set_active` (force), RIP/pattern
   rules as `h2_observe.cpp`; a missing signature turns off that hook only.
2. `h2_symbols.py` gate: add the three signatures + facts (`skull_claim` has exactly one direct caller 0x78b630 and `n < 15`; `skull_apply_opts` one caller 0x39ce0; the mask
   offset 0x48 pinned by the `8B 59 48` bytes; `0x15f25f0` array and its size 0x23 pinned by `83 FB 22`).
3. Launcher: IDs 2xxxxx are already location IDs of game 2 (`game_progress.h`), `LOCATION_CHECKED` is generic; new item id range 92000+ must be accepted by `ItemHandler`
   (today it rejects `idx >= 23` of CE) and applied only when Halo 2 is the loaded game.
4. apworld: `H2_SKULLS` generator output + data package entries, `h2_skullsanity`/`h2_skull_checks` options, items, `skulls.py` split (`_H2ANS`), tests (WorldTestBase
   for the new option combos, golden: off = old output byte-identical), frozen id table.
5. Playtest items in `docs/PLAYTEST.md` (the R list below).

## 6. Unknowns (R unless noted) and what each decides
| # | Question | Why it matters / how to settle it |
|---|---|---|
| R1 | Does `skull_claim` fire exactly once per physical pickup, with the right n, on Normal for the 8 non-Legendary skulls, and on Legendary for all 15? | Core of the checks. Observe-only log line `h2 skull claim n=..` in the first H2 session. |
| R2 | Does MCC's Halo 2 launch put the MCC skull bitmask into `settings+0x48` (so T1/T2 act on what the user picked) and is 0x38a00 called at every level start, including the next-mission chain and revert/restart? | Decides T1 vs T2 and whether forcing survives a mission transition. Log `*(u64*)(rcx+0x48)` at 0x38a00 and `skull_active[0..34]` at mission start. |
| R3 | Does `skull_set_active(id,1)` succeed in a campaign for ids outside `allowed_skull_mask` (0x15db0542)? What are 0x6a6c60 / 0x6a63b0? | If not, only 13 skulls are switchable and the rest can never be forced ON. Dump both predicates and the array after 0x38a00. |
| R4 | Is the host call in `claim_notify` the profile unlock, and does MCC unlock the skull menu entry immediately (so a skull received as an AP item vs the in-game claim interact)? | Only matters for UI messaging; checks do not depend on it. |
| R5 | MCC Halo 2 score multipliers per skull and which skulls the H2 skull menu actually lists (Foreign, Acrophobia, the H2A-only ones). | Defines the non_scoring / all / inverted forced sets and `_H2A`. Read in the menu. |
| R6 | Is the skull menu in Halo 2 the same widget class as CE's (bit index at widget+0x1C8)? | UI lock reuse. |
| R7 | Co-op, split screen, and revert-to-checkpoint behaviour of the claim script (does it re-run and re-fire?). | Idempotence is already guaranteed by AP; this only decides whether duplicate sends are noise. |
| H1 | Names of bits 5, 12, 19, 20, 22, 25, 27, 28, 30, 31, 33 (alphabetical order). | Only the skull items for non-CE, non-hidden skulls depend on these names; the 15 hidden skulls are certain except IWHBYD (n 5). Settled by the menu in R5. |
| U1 | The 65 `reach_moa` scavenger-hunt crates. | Possible extra check family; out of scope here. |

## 7. Signatures (all unique in halo2.dll on disk, `python -I tools/shared/sigscan.py <dll> "<sig>"`, 2026-11-24, build in `data/build_fingerprint.json`)
| Name | RVA | Signature (`?` = wildcard) |
|---|---|---|
| skull_claim | 0x6ef410 | `40 56 48 83 EC 50 48 63 F1 83 FE 0E 0F 87 ? ? ? ? 48 89 5C 24 60 48 89 7C 24 68 4C 89 74 24 70 0F 29 74 24 40 E8 ? ? ? ? 33 FF 4C 8D 35 ? ? ? ?` |
| skull_apply_opts | 0x38a00 | `40 53 48 83 EC 20 48 8B 59 48 F6 C3 01 74 0C B2 01 B9 0D 00 00 00 E8 ? ? ? ? F6 C3 02 74 0C B2 01 B9 02 00 00 00 E8 ? ? ? ?` |
| skull_set_active | 0x6ef3c0 | `48 89 5C 24 08 57 48 83 EC 20 48 63 D9 0F B6 FA 84 D2 74 21 E8 ? ? ? ? 84 C0 74 18 E8 ? ? ? ? 84 C0 74 0F 48 8B 05 ? ? ? ? 8B CB 48` |
| skull_active_query | 0x6eef70 | `48 89 5C 24 08 57 48 83 EC 20 48 63 D9 83 FB 22 77 54 E8 ? ? ? ? 84 C0 75 0F 48 8B 05 ? ? ? ?` |
| claim_notify | 0x6bd860 | `40 53 56 57 48 83 EC 30 48 63 DA 8B F9 E8 ? ? ? ? 48 8B F0 48 85 C0 0F 84 ? ? ? ? 4C 8B 00 48 8B C8 41 FF 50 50` |
`claim_eval` 0x78b630 has a generic evaluator-thunk prologue (matches 5 functions): not hookable by prologue and not needed. The `skull_active` array (0x15f25f0) and the allowed mask (0xdfc898) are RIP-relative in `skull_active_query` (`48 8B 05` load and `48 8D 3D` lea): a hook must derive them from those operands, never hard-code (`check_hardcoded_offsets`).

## Appendix A. Engine skull id <-> MCC bit (decompile of 0x38a00 + 0x6bd860; names: V where the CE constant exists, else H)
| engine id | bit | mask | name | name evidence |
|---|---|---|---|---|
| 0 | 9 | 0x200 | Envy | placement `envy` (V) |
| 1 | 16 | 0x10000 | Grunt Birthday Party | CE const + placement `bday_cake` |
| 2 | 1 | 0x2 | Assassins | placement `assassins` |
| 3 | 34 | 0x400000000 | Thunderstorm | CE const |
| 4 | 11 | 0x800 | Famine | CE const + placement `famine` |
| 5 | 19 | 0x80000 | IWHBYD | H (alphabetical) |
| 6 | 4 | 0x10 | Blind | CE const |
| 7 | 15 | 0x8000 | Ghost | CE const |
| 8 | 3 | 0x8 | Black Eye | CE const |
| 9 | 7 | 0x80 | Catch | CE const |
| 10 | 29 | 0x20000000 | Sputnik | CE const |
| 11 | 18 | 0x40000 | Iron | CE const |
| 12 | 23 | 0x800000 | Mythic | CE const |
| 13 | 0 | 0x1 | Anger | CE const |
| 14 | 32 | 0x100000000 | That's Just... Wrong | CE const |
| 15 | 2 | 0x4 | Bandana | CE const |
| 16 | 6 | 0x40 | Boom | CE const |
| 17 | 10 | 0x400 | Eye Patch | CE const |
| 18 | 13 | 0x2000 | Fog | CE const |
| 19 | 14 | 0x4000 | Foreign | CE const |
| 20 | 17 | 0x20000 | Grunt Funeral | CE const |
| 21 | 24 | 0x1000000 | Pinata | CE const |
| 22 | 26 | 0x4000000 | Recession | CE const |
| 23 | 21 | 0x200000 | Malfunction | CE const |
| 24 | 30 | 0x40000000 | Streaking | H (goof.xml lists it) |
| 25 | 20 | 0x100000 | Jacked | H |
| 26 | 27 | 0x8000000 | Scarab | H (goof.xml lists it) |
| 27 | 31 | 0x80000000 | Swarm | H |
| 28 | 12 | 0x1000 | Feather | H (goof.xml lists it) |
| 29 | 5 | 0x20 | Bonded Pair | H |
| 30 | 22 | 0x400000 | Masterblaster | H |
| 31 | 28 | 0x10000000 | SO...ANGRY... | H |
| 32 | 25 | 0x2000000 | Prophet Birthday Party | H |
| 33 | 33 | 0x200000000 | They Come Back | H |
| 34 | 37 | 0x2000000000 | Acrophobia | CE const |
Bits with no engine id: 8 (Cowbell), 35 (Tilt), 36 (Tough Luck): not Halo 2 skulls (V: absent from 0x38a00).

## Appendix B. Queries (reproduce; scratch scripts are in the session scratchpad, not in the repo)
- Placements: `H2Map(map).elements(scnr, 0x90, 0x54)` with palette `0x98` (0x28 B, tagRef at +0); name index at +2 into `elements(scnr, 0x48, 0x24)`; Scavenger block 0x288.
- Scripts: `build_missions.Scenario(map).scripts()` node tree (call node = type 9 string = function name, group = type 8, script-call = type 10).
- DLL: `powershell -File tools/shared/ghidra_query.ps1 -Name halo2 -Program halo2.dll [-Script XrefsTo.java] -ScriptArgs <rva,..>` for 0x78b630, 0x6ef410, 0x6bd860,
  0x6eef70, 0x6ef3c0, 0x6efc80, 0x38a00, 0x523a0, 0x68fd00, 0x55080 (`SetActiveSkulls` registration, string RVA 0xbe2cd0), XrefsTo 0x15f25f0 / 0xdfc898.
  **String file offsets from a raw scan are not RVAs** (`.rdata` is file offset + 0x1200): convert through the section table before an XrefsTo (first attempt returned 0 xrefs).
- Tables: script table row `ice_cream_flavor_stock` 0xb316d8 (eval 0x78b630), `ice_cream_flavor_available` 0xb31738 (eval 0x78b660); hud stringids at 0xb182c0.
- Suggested follow-up: `tools/h2/build_skulls.py` that regenerates sections 1 and 5.1 from the maps (placements, claim n, Legendary test) with a golden test.
