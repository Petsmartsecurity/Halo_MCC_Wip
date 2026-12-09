# Halo: Reach (MCC) skulls: what exists, whether anything can be a check, how skulls are forced, and a design (PLAN 8.REACH.SK0)
**Status 2026-12-08:** SK2 (observe fields + `skull_enable` hook), SK3 (apworld) and SK4 (DLL lock, run checks, launcher 1.2.16) are built: `docs/stage-reports/phase8-reach-SK.md`, QUESTIONS #35. Deviations from section 2.3: the lock covers the 9 pool missions only; the observe fields are separate `skullstart` / `skullwin` lines. The bit table (section 2.3, 6) is still H until the observe session.

Binary: `haloreach/haloreach.dll` (build in `data/build_fingerprint.json`), image base 0x180000000, all addresses are RVAs. Maps: the 12 campaign
`haloreach/maps/*.map` (`tools/reach/maplib.py`, `build_missions.Scenario`). Ghidra 12.2 `re-projects/reach` (`-noanalysis -readOnly`; own scratch scripts
`FindDisp.java` (instruction-operand search) run through the same headless setup, scratchpad only). Read-only throughout: no game launch, no write to the install,
no fork code touched. Tags: **V** verified in file bytes / decompile (query named), **H** inferred (evidence named), **R** needs the running game, **U** unknown.
Names like `skull_apply` are ours (the DLL is stripped). Template: `docs/research/h2-skulls.md` + its QA.

## 0. Answer in one screen
1. **Reach has NO hidden skull pickups** (V, 5 independent scans, section 1.3; QA 8.REACH.SK0 re-derived it): no placed skull object in any of the 12 maps, no skull tag in any scenario palette, no hs skull
   award/claim function (the DLL has exactly one skull hs function, `skull_enable(skull, bool)`), no call to the host claim method that H2's `claim_notify` uses. (MCC's unlock table marking
   every skull `Unlocked` proves nothing alone: it also marks H2's pickup skulls Unlocked, QA m1; it is context only.) Nothing in the campaign "finds" a skull. So **H2's 15 pickup checks and the claim
   hook have no Reach counterpart.** QUESTIONS #28 was **answered (B): skull ITEMS plus skull-run checks** ("complete with <skull> on", section 3b), which needs **no new hook** (the existing `won`
   detour + one read of the active-skull u64, QA M3). #16 Q1 (Legendary-only pickups) is replaced by an optional difficulty gate on the run checks (3b).
2. **MCC lists 15 Reach skulls** (careerdb `<HaloReach><Skulls>`, V): Bandanna, Black Eye, Blind, Catch, Cowbell, Famine, Fog, Grunt Birthday Party, Iron, IWHBYD, Mythic,
   Thunderstorm, Tilt, Tough Luck, Boots Off The Ground (the first and last are `useAtYourOwnRisk`). The playlist db shows the 13 classic ones.
3. **Engine state is ONE u64 bitmask at `G+0x1EAC8`** (G = TLS slot +0x48 game globals; the start memcpy also leaves a second, unused-by-gameplay copy at `G+0x1E8` = `G+0x10+0x1D8`, QA m2; rewriting the options BEFORE the memcpy keeps both consistent), bit = engine skull id (41 ids, 0..40, name table at 0xafc430, V). It is **assigned**
   (not OR-ed) at every `game_start` from `options+0x1D8` (`skull_apply` 0x57174, V). So forcing is a one-line rewrite of `options+0x1D8` in the existing `game_start`
   detour (T2) and can force skulls OFF as well as ON (no H2 M2 stale-state problem). `skull_enable` (hs, evaluate 0x1b83a0) is the only other normal writer.
4. **Open R**: how MCC's menu selection reaches `options+0x1D8` (bit layout = engine ids is H), and the two engine ids for Cowbell / IWHBYD (H: `superman` / `daddy`).
   The observe build already logs `options+0x1D0..+0x1EC` raw on every `start`; section 6 lists the few extra fields.

## 1. Which skulls exist, and whether any is a pickup (V unless marked)
### 1.1 Engine skull ids (hs enum `skull`, `skull_enable` accepts `id < 0x29`) and MCC identities
Name table: 41 pointers at `.data` RVA 0xafc430..0xafc570 (8 B each, index = engine id; strings 0x9d3da0..; QP raw read; the older note in `reach-base-hooks.md` 8 said 40 entries,
the last (`skull_boots_off_the_ground`, 0xafc570) is index 40). `skull_enable` bounds check `cmp [rax],0x28; ja` (V decompile of 0x1b83a0). The engine names are not MCC names.
| engine id | engine name | MCC skull | MCC bit | MCC menu order (careerdb) | MCC mult / scoring | tag |
|---|---|---|---|---|---|---|
| 0 | iron | Iron | 18 | 9 | 1.3 / yes | V (CE const 0x40000; bit-0 behaviour: no revert / game over on death, 0x58fc8, 0x59d34, H) |
| 1 | black_eye | Black Eye | 3 | 2 | 1.1 / yes | V |
| 2 | tough_luck | Tough Luck | 36 | 14 | 1.1 / yes | V |
| 3 | catch | Catch | 7 | 4 | 1.1 / yes | V |
| 4 | fog | Fog | 13 | 7 | 1.1 / yes | V |
| 5 | famine | Famine | 11 | 6 | 1.2 / yes | V |
| 6 | thunderstorm | Thunderstorm | 34 | 12 | 1.2 / yes | V |
| 7 | tilt | Tilt | 35 | 13 | 1.2 / yes | bit H (alphabetical gap between Thunderstorm 34 and Tough Luck 36) |
| 8 | mythic | Mythic | 23 | 11 | 1.2 / yes | V |
| 9 | assassin | (none in the MCC list) | - | - | - | H: pre-release name, present in `prop_challenge_is_skull_assasin`, `survival_skull_assassin` |
| 10 | blind | Blind | 4 | 3 | 1.1 / yes | V |
| 11 | superman | **Cowbell** | 8 | 5 | 1.0 / no | H: H2's Sputnik is internally `superman`; `prop_challenge_is_skull_superman`; the only unnamed engine skull left that fits |
| 12 | birthday_party | Grunt Birthday Party | 16 | 8 | 1.0 / no | V (CE const 0x10000) for the bit, H for the engine name |
| 13 | daddy | **IWHBYD** | 19 | 10 | 1.0 / no | H: "I would have been your daddy"; `prop_challenge_is_skull_daddy` next to `survival_skull_iwhbyd`; bit 19 H (H2 doc) |
| 14, 15, 16 | red, yellow, blue | (Reach custom/Firefight skulls) | - | - | - | V names; not in the MCC campaign list |
| 18 | bandanna | Bandanna | 2 | 1 | 0.0 / no | V (CE const 0x4) |
| 40 | boots_off_the_ground | Boots Off The Ground | U (H: >= 38, appended after Acrophobia 37) | 15 | 0.0 / no, `disablesAchievements` | U bit |
Other ids (17 anger, 19 bonded_pair, 20 boom, 21 envy, 22 eye_patch, 23 feather, 24 foreign, 25 ghost, 26 reserved26, 27 jacked, 28 malfunction, 29 masterblaster,
30 pinata, 31 reserved31, 32 recession, 33 scarab, 34 so_angry, 35 sputnik, 36 streaking, 37 swarm, 38 thats_just_wrong, 39 reserved39) exist in the enum but no MCC Reach menu entry
(V careerdb): never forced, never items. MCC bit indices are the shared alphabetical bit table of `h2-skulls.md` 4.2 (Anger 0 ... Tough Luck 36, Acrophobia 37); bits 8, 19, 35 are H.
Scoring classes and menu order are from `data/careerdb/careerdb.xml` (`<HaloReach><Skulls>` order, global `<Skulls>` multipliers); the engine's own Reach scoring may differ (U, as in CE/H2).
Note for the apworld: `data/skulls.py` `_REACH` is a copy of `_H4` (has Acrophobia, lacks nothing else) and is **wrong** for Reach (V careerdb: no Acrophobia; has Bandanna and Boots Off The Ground).

### 1.2 Lone Wolf is the only script that touches a skull (V)
`m70_bonus` script `f_hill_objective_control` = `(if (game_is_cooperative) (skull_enable skull_iron <bool literal>))`; the literal node value is 0xFFFFFF00 = **false** (V: in this map
0xFFFFFF01 appears 263x as `true`, 0xFFFFFF00 255x as `false`). Lone Wolf is always open with no checks (QUESTIONS #22 A), so this does not matter for the pool; it is also a
reason the T2 lock must not assume a mission's script never writes the mask. No other map calls `skull_enable`.

### 1.3 No pickup: the six scans
| # | Scan | Result |
|---|---|---|
| a | scenario placements: all 18 palettes (`scnr` Scenery .. Creatures Palette, offsets from `ReachMCC/scnr.xml`), tag name matches `skull|oddball|head_sp`, 12 maps | **0 hits** (QP `sk8.py`) |
| b | Weapons/Equipment/Scenery/Crates/Machines placements by palette tag, regex `skull|ball|head` | **0 placements** (QP `sk2.py`) |
| c | object-name table (`scnr +0xF0`), 12 maps, regex skull/bday/cowbell/iron/famine/tilt/mythic/catch/blind/fog/thunder/black eye/tough/daddy/iwhbyd | **0 hits** (QP `sk9.py`) |
| d | script names and every hs function-call node name matching `skull|metagame|campaign_|award` | only `skull_enable`/`skull_iron` (m70_bonus) and `campaign_metagame_time_pause`, `campaign_hud_objcomplete` (QP `sk7.py`) |
| e | `haloreach.dll` hs function table (one `skull_enable` row 0xa08038, evaluate 0x1b83a0); no `skull_is_*`, no `ice_cream*`, no `debug_*`, no `SetActiveSkulls` string (raw count 0) | one skull hs function only |
| f | host claim call: `call [reg+0x368]` (H2's `claim_notify` host method) | **0 instructions** (FindDisp 0x368). The 5 functions that pass `L"HaloReach"` to the host (0xf8d8c, 0x1f7edc, 0x1f80c8, 0x3aefa4, 0x47d574) use vtable +0xD0 / +0x320 / +0x3F8 and are stats/medals/campaign-results (H, bodies read), none takes a skull id |
The only "skull" object in any campaign map is the tag `objects\weapons\multiplayer\skull\skull` (weap/hlmt/mode/coll/jmad/phmo/impo) loaded in `m20` and `m50`
**without a placement** (V: not in any palette; the id appears only in the `ugh!` dependency tag and `globals\game_engine_text`, QP `sk4.py`): it is the multiplayer Oddball skull, H. MCC's
`data/ui/unlockdb.xml` marks every skull (`eUnlockItemId_skull_*`, 38 entries) `eUnlockState_Unlocked` (V) but that table also marks H2's pickup skulls Unlocked, so it does NOT
distinguish games and is not part of the no-pickup argument (QA m1); `careerdb` carries a `lockdesc` string per skull for the UI only. R: on a fresh profile is any Reach skull shown locked in the MCC menu (user observation; if yes, MCC unlocks some other way and the "lock" of this design still
works because it is ours).

## 2. Runtime hook points (V decompile unless marked; `tools/shared/ghidra_query.ps1 -Name reach -Program haloreach.dll`)
### 2.1 Skull state and its writers
`G` = `*(TLS[_tls_index] + 0x48)`; the engine's active skulls = `*(u64*)(G + 0x1EAC8)`. Writers (FindDisp on displacement 0x1EAC8, all 66 hits classified; **exactly 4 stores**):
| writer | RVA | what | caller / thread |
|---|---|---|---|
| **`skull_apply`** | 0x57174 `void (game_options*)`, size 419; store at 0x57238 `mov rax,[rbp+0x1D8]; mov [rdi+0x1EAC8],rax` | start-of-game apply: `memcpy(G+0x10, opts, 0x1EAA0)`, then clears won/lost bytes, `G+0x1EAC8 = *(u64*)(opts+0x1D8)` (assignment, **can clear**) | one direct caller: `0x56c3c` @0x56def (game globals init; XrefsTo also lists DATA refs 0x4e57270/0x4e572ac/0x4e63888, probably `.pdata`/unwind, not calls, QA m4), whose only call is `game_start` 0xa411c @0xa4164 (exactly the two `game_start` callers of `reach-base-hooks.md` 3: fresh load 0xa315a, map reset 0xa2c93); game thread (H) |
| **`skull_enable`** (hs) | evaluate 0x1b83a0 `(short fn CX, u32 args EDX, bool R8B)`; row 0xa08038 (name), evaluate at row+0x18 | fetch `{u32 id, u8 value}` via `0x865e8`; `if id < 0x29: set/clear bit id`; then `0x4e2b98(&mask)` (post-change refresh: walks all objects/players, H) | hs interpreter, game thread (H) |
| net sync | 0x10d7e0 `(…, u64 flags EDX, delta* R9)`; bit 14 of flags: `G+0x1EAC8 = delta+0xD8` | the game-options delta apply (also copies bits 12/13/15 of other options): a co-op guest takes the host's mask (H); data-referenced from tables only | R |
| Firefight | 0x10da70 `void()` (single caller 0x10ddd8) | survival skull activation (counts newly active vs the variant's skull set at `DAT_184e30388+0x748`, shows "skull activated" ids 0x780047.., sets `G+0x1EAC8`, calls 0x4e2b98) | Firefight only: out of scope |
Readers: 62 instructions in 59 functions (`TEST byte [G+0x1EAC8], 1<<k`, `MOV r64,[..]`); every gameplay reader tests the engine id as a bit, no latch or lock. Example: bit 0
(Iron) gates the can-revert/can-save test 0x58fc8 and the death -> game-over branch 0x59d34.
Contrast with H2 (`h2-skulls.md` 4.1): no byte array, no `skull_set_active`/`skull_reset`/allowed-mask/co-op record layer, no `SetActiveSkulls` (string count 0), no MCC "host_skull_id" table inside the DLL.

### 2.2 MCC's skull selection and the game-start apply
- `game_start` 0xa411c (`bool (game_options* RCX)`, already hooked by the observe build) -> `0x56c3c(opts)` (memset of the whole game state, then `skull_apply`).
- `game_options` is the 0x1EAA0-byte struct that `main_game_change` 0xa2ce4 copies to 0x27cd400 (reach-base-hooks 2); `+0x1D8` is the **u64 skull mask** (V: the load in 0x57231,
  bytes `48 8B 85 D8 01 00 00 48 89 87 C8 EA 01 00`). Who writes `+0x1D8` is in the MCC exe (not located here, U). Because gameplay reads bit 0 as Iron-like logic and not as
  MCC's alphabetical bit 0 (Anger), MCC must translate its own mask to engine ids before this point (H). **R1 settles it** (section 6): log `+0x1D8` with one known skull on.
- Revert: `checkpoint_apply` reaches `change_immediate` (and so `game_start`) only when the globals are invalid or the options differ (base-hooks 109), so an in-mission revert does
  not re-run the apply; whether `G+0x1EAC8` survives a revert/restart unchanged is R (G is not known to be checkpointed).

### 2.3 Hook proposal (T2 lock, built later; nothing built here)
- **Detect**: no detection hook (no pickups).
- **Force/lock (QA M1, the gate reads the OPTIONS, never G)**: before the original `game_start` runs, G still holds the PREVIOUS game (`skull_apply` only then memcpys the options into G, V), so a
  gate on `G+0x10` / `G+0x14E8` / the scenario would let a Firefight start after a campaign mission through. In the existing `DetourStart`, BEFORE the original, read from `opts` only: mode
  `opts+0x00 == 1`, map id `opts+0x40` in the campaign set {5005,5010,5020,5030,5035,5045,5050,5052,5060,5070,5075,5080}, game type `opts+0x14D8 == 3` (it becomes `G+0x14E8` through the memcpy, V).
  Any miss or unreadable pointer = options untouched. Native test: Firefight options with a stale campaign G are never modified; campaign options with a stale Firefight G are. Then, under
  `__try` `u64* m = (u64*)(opts + 0x1D8); *m = (*m | onEngine) & ~offEngine;` where `onEngine/offEngine` come from the tier minus the unlocked set, translated MCC bit -> engine id
  (table below). Runs on both start kinds (load and reset; the reset passes a stack copy, still valid in the detour). Zero new hooks (hook count stays 10/16, patterns 17/24).
  Alternative with the same call set: hook `skull_apply` 0x57174 (one caller; +1 hook, +1 pattern); only if the game_start options pointer is found not to reach it unchanged (it is: V,
  `FUN_1800a411c` passes `param_1` straight to 0x56c3c).
- Skull ownership/"saved mask" for later effects (F2b analog): `*(u64*)(G+0x1EAC8)` after `game_start` already contains MCC's menu skulls plus our forced ones (V flow), so "prior state of a
  bit" = that bit read just before the first effect write (no separate settings-blob mask like H2's `blob+0x48`).
- Mid-mission arrival of a skull item: not applied live (same rule as CE/H2); the next start applies it.
- Signatures (all unique on disk, `tools/shared/sigscan.py` run, 2026-12-02), `?` = wildcard:
| name | RVA | signature |
|---|---|---|
| skull_apply | 0x57174 | `48 8B C4 48 89 58 08 48 89 68 10 48 89 70 18 48 89 78 20 41 54 41 56 41 57 48 83 EC 20 8B 15 ? ? ? ? 48 8B E9 65 48 8B 04 25 58 00 00 00 41 B8 A0 EA 01 00 41 BF 48 00 00 00` |
| skull_enable (evaluate) | 0x1b83a0 | `40 53 48 83 EC 20 48 0F BF C1 8B DA 45 8A C8 48 8D 0D ? ? ? ? 48 8B 0C C1 0F B7 51 38 4C 8D 41 3A 8B CB E8 ? ? ? ? 4C 8B C0 48 85 C0 74 ? 83 38 28 41 BB C8 EA 01 00` |
| game_init (0x56c3c) | 0x56c3c | `40 56 57 41 55 41 56 41 57 48 83 EC 30 48 C7 44 24 20 FE FF FF FF 48 89 5C 24 68 48 89 6C 24 70 48 8B F1 8B 3D ? ? ? ? 48 8B 1D ? ? ? ? 48 85 DB 0F 84 ? ? ? ? 33 D2 41 B8 D0 E0 8A 06` |
  Facts to pin in the hook-symbols gate: mask offset `+0x1D8` and store displacement `0x1EAC8` (bytes `48 8B 85 D8 01 00 00 48 89 87 C8 EA 01 00` at skull_apply+0xBD), options size `A0 EA 01 00`,
  `skull_apply` single caller 0x56c3c@0x56def, `game_init` single call from `game_start`@0xa4164, `skull_enable` bound `83 38 28` and displacement `C8 EA 01 00`. The `G+0x1EAC8` displacement is a
  struct offset (not an RVA), same class as the existing `G+0x1EAB8` constants.
- MCC bit -> engine id table for the DLL (`kReachSkullBits`, H until R1): `{2:18, 3:1, 4:10, 7:3, 8:11, 11:5, 13:4, 16:12, 18:0, 19:13, 23:8, 34:6, 35:7, 36:2}` (Bandanna, Black Eye,
  Blind, Catch, Cowbell, Famine, Fog, GBP, Iron, IWHBYD, Mythic, Thunderstorm, Tilt, Tough Luck). Boots Off The Ground (engine 40) is never forced.

### 2.4 Timed-skull effects later (note only)
`skull_enable(id, value)` is a real hs function (no per-skull script globals like H2's `debug_ice_cream_flavor_status_*`, string count 0), so Reach "skull traps" (ADR-006 `skull:<name>`,
including the reserved 81111 Tilt, which has a Reach cell) can post `(skull_enable skull_tilt true)` through the same HaloScript post path, or call the evaluate's logic natively (set bit +
`0x4e2b98(&G+0x1EAC8)`, H that the refresh is needed so units notice). Restore rule: read the bit before the first write (section 2.3). The mask is in `G`, not a `.data` byte array, so
whether a revert re-asserts it is R (a revert may restore `G`); a Lone Wolf script can overwrite Iron (1.2). Co-op: the 0x10d7e0 delta apply pushes the host's mask to guests, so effects must run host-side (QUESTIONS #18).

## 3. Proposed apworld design (mirrors H2 skullsanity; nothing built)
- **Checks: no pickup checks** (section 1.3); ID block `B+21/22` (B = 600000+1000n) stays reserved/unused. **Skull-run checks are the user's answer to QUESTIONS #28 (B)**: section 3b.
- **Items**: one per MCC Reach skull, id **`96000 + MCC bit`** (game digit 6, same pattern as H2 `92000 + bit`, H3 `93000..`; ADR-007/constants.py `#6 = Reach`; 96000..96037 collides with
  nothing: CE 90001.., H2 92xxx, H3 93xxx, effects 81xxx, locations >= 100000). Name `"<Skull> Skull (Halo Reach)"` (must not contain "Access"/"Complete"; the `"Skull" in name` parser is bypassed by a
  dict lookup like `H2_SKULL_ITEMS`). 14 items:
| item | id | scoring class (MCC careerdb) | classification (mirrors H2) |
|---|---|---|---|
| Black Eye, Blind, Catch, Famine, Fog, Iron, Mythic, Thunderstorm, Tilt, Tough Luck | 96003, 96004, 96007, 96011, 96013, 96018, 96023, 96034, 96035, 96036 | scoring (10) | progression |
| Bandanna (as "Bandana", the apworld's name), Cowbell, Grunt Birthday Party, IWHBYD | 96002, 96008, 96016, 96019 | non-scoring (4) | useful; **progression when run checks are on and the tier locks them** (they gate locations, 3b) |
  Boots Off The Ground: no item (QUESTIONS #28 b). Why the two `useAtYourOwnRisk` skulls differ (QA m6): Bandanna has no achievement side effect and is a pool item in H2 (precedent); Boots Off The
  Ground is the only one with `disablesAchievements` (V careerdb) and 0.0x. `skulls.py` `_REACH` := those 14 names; `_REACHNS` := the 4 non-scoring (`NON_SCORING` already contains all four names; Blind is scoring in careerdb, as in CE).
- **Tiers** `reach_skullsanity` (off / non_scoring / all / inverted), identical meanings to CE/H2: non_scoring = the 4 non-scoring skulls locked off until received; all = scoring skulls locked ON,
  non-scoring locked off, an item lifts the lock; inverted = everything locked off until received. Locked set = the 14 only (never Boots Off The Ground, never skulls with no MCC entry). `slot_data`:
  `reach_skullsanity` (int); CE/H2-only seeds stay byte-identical (golden tests, LESSONS 2026-11-24).
- **Logic**: `reach_skulls_required` Range (0..10, default as H2's `h2_skulls_required`): with tier `all`, a Reach mission's completion needs that many unique scoring Reach skull items
  (`HasFromListUnique(*REACH_SKULL_SCORING, count=...)`, as rules.py for H2); the final mission included, like chapters. Hidden fill check: the Reach-only pool has 9 Complete + 28 chapter locations
  (Shipbreaker excluded, #25) = 37 vs 8 Access (1 precollected) + up to 14 skull items = 22, so fill has room; with Reach alongside others it only gets easier.
- **Launcher/DLL (QA M2)**: Reach skull items get their **own per-game mask** `g_reachSkullItems` (u64 of MCC bits), NOT CE's `g_unlockedMask` (CE items 90001.. already set MCC bits in it,
  `skull_hook.cpp` `kDisablerBits`; sharing would let a CE Iron item lift the Reach Iron lock, breaking #16 Q2) and it is recorded **whenever `ITEM_RECIVED: 96000..96037` arrives, whatever game is
  loaded** (like `MissionAccess::m_unlocked[digit]`, `gen3_lock_logic.h`), so an item received during CE/H2/H3 still counts when Reach starts. The Reach detour reads only that mask and the Reach
  tier, and translates through `kReachSkullBits`. The mask/tier are read on the game thread: atomics or the existing mutex (QA m7). The CE/H2 `ApplyForcedSkulls` pointer-chain path stays skipped for Reach (`dllmain.cpp:517-524`); the lock lives in the game_start detour (section 2.3) and reads the tier of the
  LOADED game. The MCC skull-menu widget lock (`DetourSkullSetEnabled`, bit index at widget+0x1C8) for the Reach menu: R (is it the same widget class and are bits the same).
- **Co-op (#18)**: the lock rewrites options before `game_start` on each PC; both launchers hold the same slot, so both compute the same mask; the guest additionally receives the host's mask via the
  0x10d7e0 delta (H). R: log both PCs.

## 3b. Skull-run checks (QUESTIONS #28 answered (B)): "complete with <skull> on"
**Mechanism (no new hook, QA M3).** The `won` detour already counts only script-path completions on campaign map ids with `gtype==3` (reach-base-hooks 4). At that moment read
`W = *(u64*)(G+0x1EAC8)` (G valid inside the hook). The DLL also keeps `S` = the same mask read right after the original `game_start` returned (F2 `gskull_post`, re-taken on every start incl. map
reset). **Check rule: skull k counts when its engine bit is set in `S & W`** (on at the start AND still on at the win). Requiring `S` makes a timed skull trap / a mid-mission `skull_enable`
(effects phase, Lone Wolf script) unable to mint a check; requiring `W` means a skull cleared mid-mission does not count. Both are plain u64 reads, no game calls. The win mission id is
the options map id (pool ids only, 9 missions per #22: Noble Actual, Credits, Lone Wolf never count). Duplicates are harmless (AP location set; co-op both clients send, #18).
**Which skulls.** All 14 pool skulls (careerdb order frozen as index i = 1..14: Bandana 1, Black Eye 2, Blind 3, Catch 4, Cowbell 5, Famine 6, Fog 7, Grunt Birthday Party 8, Iron 9, IWHBYD 10,
Mythic 11, Thunderstorm 12, Tilt 13, Tough Luck 14), not only scoring ones: the non-scoring four are the ones the tiers lock, so excluding them would drop the interesting checks. Boots Off The
Ground never.
**Sizing (the explosion guard).** Per mission x skull = 9 x 14 = 126, too many by default. Option `reach_skull_run_checks` (Choice):
| value | locations | id | note |
|---|---|---|---|
| off | 0 | | |
| **any_mission (default)** | **14**: "Skull Run - <Skull> (Halo Reach)" | `600100 + i` = 600101..600114 | one check the first time that skull is on through any pool-mission win; region = Reach (needs any Reach pool mission's Access) |
| per_mission_scoring | 90 (9 x 10 scoring skulls) | `B + 100 + i` = `600000 + 1000n + 100 + i` (n 2..11 pool numbers per missions.json) | needs that mission's Access |
| per_mission_all | 126 (9 x 14) | same `B + 100 + i` | |
IDs: `600101..600114` are below the first mission block (601000), `B+101..B+114` clear of Complete (B), chapters (B+11..B+14), reserved skull block (B+21/22) and ODST-style type ranges
(B+800..); max 612114 < 700000, no clash with CE/H2/H3, effects 81xxx, items 96xxx, kills >= 1e9. `any_mission` ids are not tied to a mission so they cannot be created before a Reach
mission exists; they stay valid when per-mission modes are added later (append-only).
**Logic.** A skull-run location needs (a) the Access of its mission (per-mission modes) or of at least one Reach pool mission (any_mission), and (b) the skull's Reach item **iff the tier locks
that skull off**: non_scoring -> the 4 non-scoring need their item; inverted -> all 14 need theirs; all -> scoring skulls are forced ON (free), non-scoring need theirs; off -> free (the player
enables the skull in the MCC menu). Consequence: with run checks on, the 4 non-scoring items become **progression** (they gate locations); scoring ones already are. Fill room: Reach-only
default = 37 + 14 = 51 locations vs 8 Access + 14 items.
**Legendary interplay.** Reach skulls are difficulty independent, so the default does not gate on difficulty. Optional Toggle `reach_skull_run_legendary_only` (default off, mirrors #16 Q1's spirit):
the win must be on Legendary (`G+0x1E4` difficulty, logged by observe; value mapping R). Needs one more byte read in the won detour; ships with the checks or later without ID changes.
**What can go wrong.** Iron: death ends the run before a win, so the check is naturally earned only by finishing (fine). A revert keeps the mask (R4), so `S` stays valid; an insertion-point
restart re-runs `game_start` and re-takes `S`. Pre-existing menu skulls count too (the user's own menu choice is a valid way to earn a run check; the lock only removes skulls they have not
been given). The 12 `won` replays (guarded once per start) cannot double count.

## 4. What the Reach observe session must additionally log (to confirm the R items)
The shipped observe build (`reach_observe.cpp`, `REACH:` lines) already prints `rawB=` = the 7 dwords at `options+0x1D0..+0x1EC` on every `start` (dwords 2,3 = the u64 mask) and the difficulty
`opts+0x1D4`. Additions (all read-only, SEH, log-only; budget: +1 hook = 11/16, +1 pattern = 18/24):
| # | Field / event | Where | Why (R it settles) |
|---|---|---|---|
| F1 | `skullopts=<hex u64 *(opts+0x1D8)>` as its own named field on every `start` (kind load/reset) | game_start detour | R1: MCC menu -> options bit layout |
| F2 | `gskull_pre=<hex u64 *(G+0x1EAC8)>` before the original and `gskull_post=<hex>` after it, same `start` line | game_start detour | R2: the apply is an assignment; stale value on a reset; G readable then |
| F3 | new event `ev=skull_enable` (hook the evaluate 0x1b83a0): `fn=<CX> before=<hex u64> after=<hex u64> map=<id> tid=<thread> gtype=<G+0x14E8>` (no argument decoding needed: the changed bit is `before^after`) | new hook (pattern above) | R3: does MCC or any script besides Lone Wolf call it; the hs path works; thread |
| F4 | `gskull=<hex>` appended to the existing `revert`, `restart`, `won`, `change`, `menu` lines (read `G+0x1EAC8` when G is valid, else `-`) | existing hooks | R4: does the mask survive revert/restart/next mission/return to menu |
| F4b | on the `won` line (script-path only): `skull_win=<hex u64 G+0x1EAC8>`, `skull_start=<hex, the gskull_post of the start this win belongs to>`, `skull_and=<hex S&W>`, `diffG=<G+0x1E4>`, map id | won detour | R8: the run-check rule (S&W) on a real win; difficulty byte values for the optional Legendary gate |
| F2b | `gcopy=<hex u64 *(G+0x1E8)>` next to `gskull_post` (QA m2) | game_start detour | R2: the second copy equals the first |
| F5 | `ev=skull_delta` only if cheap: log `flags` and `delta+0xD8` of 0x10d7e0 when `flags & 0x4000` (data-only target; skip if it needs a hook) | optional, co-op session | R5: guest receives the host mask |
| F6 | `gtype`, map id, `diffO`, `diffG` (already on `start`) | existing | context for each mask sample |
User procedure for the session (no new code needed beyond F1..F4): (1) start a Reach mission with NO skulls and note `skullopts`/`gskull_*`; (2) repeat once per skull in the MCC menu with exactly one skull on (14 starts: Bandanna, Black Eye, Blind, Catch, Cowbell, Famine, Fog, Grunt Birthday Party, Iron, IWHBYD, Mythic,
Thunderstorm, Tilt, Tough Luck; Boots Off The Ground optional) and record the single set bit: that gives the exact bit<->name table (settles Cowbell = bit 11, IWHBYD = bit 13, Tilt = 7, Bandanna = 18); (3) with Iron on, die and
confirm the game behaves Iron-like (confirms bit 0); (4) revert and restart with a skull on, then load the next mission, then return to the menu and start again (F4); (5) Lone Wolf once (F3); (6) a fresh-profile look at the
skull menu: any entry locked? Screenshot is enough. (7) co-op two-PC run with Iron or any skull on, both logs (F2, F5). (8) run-check rehearsal (F4b): finish one short pool mission with one non-scoring skull on from the menu (e.g. Cowbell) and
confirm `skull_and` holds exactly that bit; then one finish with the skull switched off mid-way is NOT possible from the menu, so test the S-only case with a revert after a death instead; finish once on
Normal and once on Legendary to read `diffG`. (9) after a forced start, a death + revert must show no stray `change`/`start` pair (QA m3: the forced options persist in the
`main_game_change` copy 0x27cd400; the revert's options-differ test must still see "same").

## 5. Build split and tiers
| step | content | tier | needs |
|---|---|---|---|
| SK0 (this) | research doc + QUESTIONS #28 | T2 | Opus QA before SK1 |
| SK1 | Opus QA of this doc (re-derive: the 6 no-pickup scans, the 4 writers, bit<->name H items, the signatures, `_REACH` finding) | T2 | SK0 |
| SK2 | observe additions F1-F4, F2b, F4b (+F5 optional) in `reach_observe.cpp` + its gate rows (new pattern `skull_enable`, facts pinned above), `reach_base_hooks.json` baseline keys, `tests/test_reach_base_hooks.py` | T2 | SK1 GO |
| (session) | user plays the section 4 procedure; telemetry summarised by `tools/reach/summarize_telemetry.py` (add the skull fields) | - | SK2 |
| SK3 | apworld: Reach game row (8.REACH.A), `tools/reach/build_skulls.py` -> `data/reach/skulls.json` (names, ids, scoring from careerdb, frozen bit table and frozen run-check index 1..14), run-check locations (`reach_skull_run_checks`, ids 600101..614 / `B+100+i`), progression classification of locked items -> generated `reach_skull_data.py`, `skulls.py` `_REACH/_REACHNS` fix, options `reach_skullsanity`/`reach_skulls_required`, items (96000+bit), rules, tests (WorldTestBase tiers; golden CE/H2/H3 byte-identical with Reach off; frozen id->name table) | T2 | SK1; independent of the session except the H bits, which only the DLL uses |
| SK4 | DLL lock + run checks: `kReachSkullBits` (frozen from the session), game_start detour rewrite gated on OPTIONS (M1), per-game `g_reachSkullItems` mask recorded at any time (M2), `S` capture + `S&W` at `won` -> `LOCATION_CHECKED`, `ItemHandler` 96000.., hook-symbols gate rows, native tests (mask arithmetic, tier table, gating that Firefight is untouched) | T3 (changes game state) | SK2 session results + SK3 ids |
| SK5 | playtest list (docs/PLAYTEST.md): non_scoring/all/inverted on a Normal mission, item received -> next start unlocks it, Lone Wolf unaffected, co-op | - | SK4 |
Timed Reach skull traps (ADR-006) are a later FX step (section 2.4), not part of the first release unless asked.

## 6. Unknowns and what each decides
| # | Question | Tag | Settled by |
|---|---|---|---|
| R1 | MCC menu bit -> `options+0x1D8` layout is the engine id order (iron = bit 0)? | H | F1 + procedure step 2; decides the whole forcing table |
| R2 | Engine ids of Cowbell (11 `superman`) and IWHBYD (13 `daddy`); is engine 9 `assassin` reachable from the MCC menu at all | H | procedure step 2 |
| R3 | Bit for Boots Off The Ground in MCC's mask; the menu widget class/bit index for Reach | U | optional step 2 (BOTG), widget capture of the existing menu hook |
| R4 | Does `G+0x1EAC8` survive revert / restart / next mission / menu return; can a Lone Wolf script re-enable Iron after our lock (only matters in Lone Wolf, no checks) | R | F2, F4, F3 |
| R5 | Is any skull locked in the MCC menu on a fresh profile; is the menu affected by our lock (UI shows the player's pick while the game runs the forced set) | R | step 6; same UX issue as CE/H2 |
| R6 | Co-op: does the guest's mask equal the host's after the 0x10d7e0 delta; who applies the lock | R | F5 / co-op session (QUESTIONS #18) |
| R8 | Run-check rule `S & W` on a real win; difficulty byte values; `won` reads G validly | R | F4b, procedure 8 |
| R9 | Forced options persist in the `main_game_change` copy; revert must not trigger `change_immediate` | R | procedure 9 (QA m3) |
| R7 | Which fields of `opts` between +0x1D0..+0x1EC besides the mask are meaningful (difficulty at +0x1D4 is known) | R | rawB already logged |
| U1 | Who writes `options+0x1D8` (MCC exe) and whether it differs for "Continue" vs "New" | U | exe not decompiled; unnecessary if R1 holds |
| U2 | The 0x4e2b98 refresh body (effects of skull changes on existing units) | H | only matters for live toggling (timed effects) |
| M5 | No MCC-bit -> engine-id table exists in the DLL (byte scans 0 hits, QA m5): the translation is in the MCC exe or a switch; F1 settles it, the design is unaffected | H | F1 |
| H1 | The skull weapon tag in m20/m50 is only a loaded dependency (Oddball model), no hidden mechanic | H | would need the whole `ugh!` list; not needed (no placement, no script) |

## 7. Queries (reproduce)
- Palette/placement/object-name scans: `ReachMap` (`tools/reach/maplib.py`) + `build_missions.Scenario`, scnr offsets from `upstream/Assembly/.../ReachMCC/scnr.xml` (Weapons 0x15C/0xD0, Weapon Palette 0x168, Object Names 0xF0, palettes list
  `grep 'Palette" offset'`; palette tagRef id at +0xC of each 0x10-byte element; tag id = `(salt<<16)|index`, salt = the i16 at +2 of the tag index item); script walk `Scenario.scripts()`.
- DLL: `tools/shared/ghidra_query.ps1 -Name reach -Program haloreach.dll -Script Decompile.java -ScriptArgs 0x1b83a0:0x57174:0x56c3c:0x10d7e0:0x10da70:0x4e2b98:0xa411c`; `XrefsTo.java` 0x56c3c, 0x57174,
  0x1b83a0, 0x985ed8 (wide `L"HaloReach"`, 0x985ed8 = file 0x982ed8..); scratch `FindDisp.java` (any instruction operand equal to a constant: 0x1EAC8, 0x368).
- Raw reads (`rb`): name table 0xafc430.., script-table row 0xa08038, `L"HaloReach"`; `data/careerdb/careerdb.xml` `<HaloReach><Skulls>` (lines ~1653-1669) and global `<Skulls>` (~2253-2300); `data/ui/unlockdb.xml` lines 20-62.
- Signatures: `tools/shared/ghidra_sig.ps1 -Binary <dll> -Rvas 0x57174,0x1b83a0,0x56c3c` then `python -I tools/shared/sigscan.py <dll> "<sig>"` (each returned its own RVA only).
