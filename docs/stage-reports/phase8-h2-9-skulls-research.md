# PLAN 8.H2.9: Halo 2 skull research (QUESTIONS #13)

Research only: no fork code, no game launch, no write to the MCC install. Full findings: `docs/research/h2-skulls.md`.

## Answers
1. **Skulls (V).** 15 hidden skulls, one per mission 01a..08b except 00a (Outskirts has two): weapon placements of `ball\head_sp` (07a: `ball\head`) created by
   scenario scripts; table with object, position, script and condition in section 1. 7 need Legendary (That's Just Wrong, Thunderstorm, IWHBYD, Catch, Ghost, Iron,
   Black Eye), 8 do not. Tracking: the script calls hs `ice_cream_flavor_stock(n)`, n 0..14 = engine skull id; MCC is told through a host call (profile unlock), no hs global.
2. **Hook (V).** Detect: `skull_claim` 0x6ef410 `void(int n)`, one caller (eval 0x78b630), unique signature. Toggle: MCC's u64 skull mask (`settings+0x48`, same bits as CE) is applied
   by `skull_apply_opts` 0x38a00 (only caller 0x39ce0, level-start slot) through `skull_set_active` 0x6ef3c0 into the byte array 0x15f25f0 (35 ids); the Saber `SetActiveSkulls` path 0x523a0 also ends there.
3. **Design.** Locations `B+21` (+22 Outskirts) = 15 IDs (202021..215021); items `92000 + MCC bit`; `h2_skullsanity` mirrors the four CE tiers; forcing by detouring 0x38a00.

## Not verified
Runtime items R1-R7 and the H names in section 6 (flow of the MCC mask into Halo 2, 0x6a6c60/0x6a63b0, MCC multipliers, menu widget). IWHBYD for n 5 is H.

## Side findings
- apworld `skulls.py _H2A` lacks Foreign although the engine has it; `_H2ANS` is empty.
- 65 `reach_moa` "scavenger hunt" crates (not skulls/terminals) exist in 13 maps; purpose U.
- dllmain.cpp:512 still skips ApplyForcedSkulls while halo2.dll is loaded (correct until T1/T2 is chosen).

## Questions for the user
Q1 default for the 7 Legendary-only checks (all / non-Legendary only / option); Q2 shared item per skull name across games vs `"(Halo 2)"` items; Q3 should `all` tier force every scoring H2 skull on (as CE)?

## Next
8.H2.9b generator + apworld + observe-only `skull claim` log in the H2 session; 8.H2.9c forcing + checks after R1-R3.
