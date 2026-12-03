# 8.REACH.SK0 QA (T2, Opus): Reach skulls research (`docs/research/reach-skulls.md`, QUESTIONS #28)

Read-only throughout. Re-derived independently: own map scan (`ReachMap`/`Scenario`, 12 maps), raw DLL reads, Ghidra Decompile/XrefsTo, `sigscan.py`.

## Verified (agree with the doc)
- **No hidden pickups: holds.** My scan of all 12 maps (tag names in object classes, every hs call-node name, script names, string ids) finds only the
  m70_bonus `skull_enable`/`skull_iron` call. No datapad/collectible object tag. The Oddball `objects\weapons\multiplayer\skull\skull` set in m20/m50/m70 is loaded with no placement.
  This matches the original game, where every Reach skull was available from the start. DLL: one `skull_enable`, no `SetActiveSkulls`/`skull_is*`.
- Name table 0xafc430: 41 entries, index 40 = `boots_off_the_ground` (raw read). `skull_enable` bound `< 0x29`. The 4 writers hold: raw bytes give 3 `mov [reg+0x1EAC8]` stores
  (skull_apply, net 0x10d7e0, Firefight 0x10da70) plus skull_enable through `mov r11d,0x1EAC8`. 0x4e2b98 only reads the mask (decompile).
  `skull_apply` assigns `G+0x1EAC8 = opts+0x1D8`. Its caller 0x56c3c is called only from game_start@0xa4164. The 3 signatures are unique (sigscan).
- Cowbell=`superman` and IWHBYD=`daddy` are strong H. Engine ids 0..8 are the 9 primary skulls; 10..13 (blind, superman, birthday_party, daddy) mirror H3's secondary
  set (Blind, Cowbell, GBP, IWHBYD). A `skull_secondary_superman` string also exists. Observe must log single-skull starts for Cowbell, IWHBYD, Tilt and Bandanna (step 2 does).
- `_REACH`/`_REACHNS` are dead data: `GAME_SKULLS`/`NON_SCORING_SKULLS` are only indexed with `"ce"` (items.py:9,153,158; generate_early.py:97), so fixing them changes no seed or golden.
- IDs 96002..96036 are free: CE 90001..90023, H2 92000..92037, H3 93xxx reserved, effects 81xxx, Access >= 200000, kills >= 1e9.

## Major
**M1. The force gate must read the options, not G (Firefight safety).** Section 2.3 gates the pre-original rewrite "on the campaign map-id set + gtype==3 (as the kill gate)".
`DecideGate` takes gtype/mode/map from G and the scenario. Before the original runs, those still hold the PREVIOUS game's values, because `skull_apply` only then does
`memcpy(G+0x10, opts, 0x1EAA0)` (V, decompile 0x57174). So a Firefight start right after a campaign mission would pass the gate and get campaign skulls forced into its options.
Fix: gate on `opts+0x00` mode==1, `opts+0x40` map id in the campaign set and `opts+0x14D8` gtype==3. The last one becomes G+0x14E8 through the memcpy (V).
Add a native test: Firefight options with a stale campaign G must not be touched.

**M2. Reach skull items need their own mask, recorded at any time.** Section 3 (Launcher/DLL) says 96000+b sets "bit b of `g_unlockedMask` (shared with CE/H2)",
"only while haloreach.dll is the loaded game". Two problems:
(a) CE items 90001.. already set MCC bits in that same mask (skull_hook.cpp:451, `kDisablerBits`). A CE Iron item would then lift the Reach Iron lock, which breaks #16 Q2 (separate items per game).
(b) A Reach skull received while CE/H2/H3 is running is dropped.
Fix: keep a per-game Reach mask that is filled whenever the item arrives, as `MissionAccess::m_unlocked[digit]` does (gen3_lock_logic.h). The Reach detour reads only that mask.

**M3. QUESTIONS #28 option B is priced wrong.** It says B "needs a new hook". "Complete <mission> (or any Reach mission) with <skull> on" needs no new hook:
the existing `won` detour (script-path completion only) plus one read of `G+0x1EAC8` at `won` (F4 already plans `gskull` on `won`) is enough.
Logic: the check needs that skull's Reach item when the tier locks it off (non_scoring/inverted), and is free otherwise.
#23 asked for "like Halo 2" (15 checks), so the user should weigh B at its real cost. Keeping (A) as the default is still reasonable; reword B and give the 14-check count.

## Minor
- m1 The unlockdb point does not tell games apart: the same table marks H2's pickup skulls (Envy, Sputnik, Assassins) `Unlocked`. Drop it from the no-pickup argument; the other 5 scans carry it.
- m2 The memcpy leaves a second copy of the mask at `G+0x1E8` (G+0x10+0x1D8). "ONE u64" should name it. Forcing before the copy keeps the two consistent; F2 should log it.
- m3 On a fresh load the detour rewrites the persistent options (main_game_change copy 0x27cd400). R: after a forced start, check that a revert triggers no `change_immediate` (options-differ test, base-hooks 109). Watch for a stray change/start pair in the session.
- m4 XrefsTo also lists DATA refs (0x4e57270, 0x4e572ac, 0x4e63888; probably .pdata/unwind). Say so, so that "single caller" is exact.
- m5 A byte scan finds no MCC-bit -> engine-id table in the DLL (0 hits for the expected sequences as u8/u16/u32/u64). The translation may still be a switch in the DLL or in MCC; F1 settles it, and the design is unaffected.
- m6 Bandanna is also `useAtYourOwnRisk` in the Reach careerdb, like Boots Off The Ground, yet it goes in the pool. That matches H2, but #28(b) should say why the two flagged skulls are treated differently.
- m7 Reading `g_unlockedMask`/the tier on the game thread must stay under the existing mutex (or be atomic). Note it for SK4.

## Verdict
**GO-with-fixes.** The central claim (no Reach skull pickups), the hook points and the ID block all hold. Fix M1 and M2 in section 2.3/3 and M3 in QUESTIONS #28 before SK2/SK3.
SK4 stays T3 and waits for the observe session.
