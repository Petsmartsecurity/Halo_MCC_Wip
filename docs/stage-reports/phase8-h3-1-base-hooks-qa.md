# QA (T2, read-only): PLAN 8.H3.1 Halo 3 base hooks (root commit 8989bfb)

Reviewed: `docs/research/h3-base-hooks.md`, `docs/stage-reports/phase8-h3-1-base-hooks.md`, `data/halo3/h3_base_hooks.json`, `tests/test_h3_base_hooks.py`.
Re-verified independently against the installed `halo3/halo3.dll` (Ghidra 12.2 `re-projects/halo3`, `-noanalysis -readOnly`, own query script; PE bytes
opened `rb`). No game launch, no write to the install. Scratch outputs: session scratchpad `qa9/` (c.out, d.out, cge.py), not in the repo.

## Verdict
**GO** for the observe-only H3 build (8.H3.5-style logging hooks). No blockers, no majors. The R list in section 10 stays the gate for any
non-observe behaviour (locking, quit sequence, MISSION_LOAD on map reset).

## Confirmed (tried to disprove, held)
| Claim | Independent evidence |
|---|---|
| `main_game_start` 0x12f778 has exactly two direct callers | XrefsTo: UNCONDITIONAL_CALL from 0x12ea5e (in 0x12e6d8, ret 0x12ea63) and 0x12e482 (in 0x12e1dc, ret 0x12e487); the third ref is unwind data. No other DATA ref (no function-pointer use). |
| Classification load vs map reset | 0x12e6d8 calls it only after `main_game_load_map` succeeds, with the caller's options pointer; 0x12e1dc logs "map reset", `memcpy`s the running options from G+0x10 (0xfb60 B) to its stack and calls it with that copy, setting 0x21a159c around the call. Both pointers are live for a post-hook. |
| `+0x40` = MCC map id, `+0x3c` = campaign id | 0x12eef0: `if (*(int*)(o+0x3c)==1 && (*(int*)(o+0x40)==0xc30 || ==0xc26))`; passes `(o+0x3c, o+0x40, o+0x44)` to 0x9b970, which compares them with scenario `+8/+0xC` (and accepts -1/-2 wildcards, as the doc says). 0x12e6d8 also gates on `*(int*)(o+0x40) != -1`. Test `test_scenario_ids_match_missions` passes on all 11 maps. |
| `+0x15c` = difficulty, G+0x16c | 0xeff14: `G[0x10]==1 ? *(short*)(G+0x16c) : 1`; 0xefbe0 compares `+0x15c` when mode == 1; 0x12e1dc rebuilds options from G+0x10, so G offset = opts offset + 0x10. Order: extra support from `actor_died` 0x560bfc, which maps `eff14()==2 -> 2, ==3 -> 3` (heroic/legendary), consistent with 0..3 = easy..legendary (still H/R as stated). |
| Engine object is the halo1 layout | `CreateGameEngine` 0xc2ec: `_aligned_malloc(0x460,0x20)`, vtable 0x761b40, SLISTs at +0x420/+0x430/+0x440, global 0xa3ca90. Slot 2 0xb340 (vtable+0x10) memcpy 0x2bf30 B + host -> 0xa3cab8 + `CreateThread(0x400000, 0xa120)`; slot 3 0xb3e8 (vtable+0x18) pops +0x440, pushes +0x430, derefs ctx only for msg 0x10/0x11/0x13/0x18 and copies 16 B for 0x12; slot 9 0xbf68 (vtable+0x48) `_strdup` + push. |
| CE engine scan works unchanged | Simulated `shell_command.cpp`'s scan (last `48 89 /r` with mod 00 rm 101 in 1024 B from the export) on all three dlls: halo3 has exactly one match (+0xc4 -> 0xa3ca90), so "first" (doc) and "last" (CE code) agree; halo1 still resolves to its own global. |
| HS channel | "HS: " (0x761b38) and "MPBOT: " (0x761b30) are referenced only from the pump 0xb468 (0xbdf0 / 0xbdd6). |
| `game_won` impl 0xf053c, dedupe byte | Decompile: sets `G[0xfb80]=1` unconditionally (after `game_globals_valid`), campaign branch sends host `+0x18(host,2)` and sets 0x21a159d; callers 0x1f2f84 (script) and 0x1c9e8 (event handler). No once-only guard, as stated. |
| Scenario pointer anchor | `main_game_start`+0x24 `48 8B 05` -> 0xa46a08; writers of 0xa46a08 are only 0x9b970 (zeroes on mismatch), 0x9bac4 and the loader 0xa6538. |
| Signatures / anchors / call sites | `python -m unittest tests.test_h3_base_hooks`: 5 tests OK (26 signatures unique at RVA, 6 anchors, call sites, scenario ids). |
| Hook prologues | 0x12f778 `mov r11,rsp; push rbp; push rsi` (5 B, no RIP operand); 0xb3e8 / 0xbf68 / 0xf053c start with a 5-byte `mov [rsp+8],rbx`; 0x560bfc `mov [rsp+8],ecx; push rbx`. No internal branch into the first 20 bytes of 0x12f778, 0xb3e8, 0xf053c, 0x189114, 0x560bfc (flow scan). |

## minor
- m1. 0x12e6d8 calls the host **twice**: `host->vtbl[+0x18](host, 0xD)` **before** loading (0x12e8ac `mov edx,0xd` / 0x12e8b7 `call [rax+0x18]`, for every non-NULL, non-menu options)
  and `(host, 1)` after a successful start. Section 7.3's code list omits 13; add it (it is a usable "load starting" marker for telemetry).
- m2. `main_game_change` 0x12e4fc has seven direct callers (0x46014, 0x12ebc4, 0x9ebbc, 0x12f640, 0x12fb1c, 0x12fbcc, 0x1ce468); section 7.4 A names two. Before using it as a lock
  point, classify all seven (several are menu/return paths that pass mode 3 or NULL).
- m3. A checkpoint "continue" through 0x9e99c -> 0x12e6d8 -> 0x12f778 returns to 0x12ea63 and is therefore classified as a **fresh load** by the return-address rule. Harmless for
  MISSION_LOAD (the launcher tolerates repeats), but the observe build should log the caller of 0x12e6d8 too (0x12e6c3 vs 0x9ea30 vs 0x12f6a1) so telemetry can tell them apart.
- m4. `cinematic_set_title_impl` 0x189114 has a RIP-relative `mov edx,[rip+_tls_index]` at +4, inside the 5-byte patch window. MinHook relocates it (trampoline within +-2 GB), but
  note it in the hook table; `game_difficulty_get_real_impl` (RIP operand at +0) must stay un-hooked as the doc already says.
- m5. Slot-3 detour: the CE detour body is pointer-safe, but any H3 logging must not dereference `ctx` for msg 0x10-0x13/0x18 (MCC-owned pointers) and must not read game TLS
  there (slot 3 runs on the MCC/host thread, H). The doc says the TLS part; add the ctx part.
- m6. CE's locked-mission quit sequence (0x0, 0xD, 0x1 via slot 3) maps to real H3 pump handlers (0xD in campaign sets 0x2d42564/5 "exit requested"), but the effect is R; keep it
  behind the section 10 item 10 approval, as written.

## Hook-safety summary for later DLL work
Safe as specified (observe-only): post-hook 0x12f778 classified by return address computed from the call sites; pre/post 0xf053c reading `G[0xfb80]` via the dll's own
`_tls_index` on the game thread; 0x189114; slot 3/9 by vtable address (vtable slots verified). Nothing found that makes the planned observe-only hooks unsafe.
Not yet safe: any lock/refuse behaviour (7.4) and anything that reads `G` from a non-game thread.
