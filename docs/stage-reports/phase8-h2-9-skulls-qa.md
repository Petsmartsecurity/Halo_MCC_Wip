# QA (T2, read-only): PLAN 8.H2.9 Halo 2 skull research (root commit 151bf0a)

Reviewed: `docs/research/h2-skulls.md`, `docs/stage-reports/phase8-h2-9-skulls-research.md`. Re-verified independently against the installed
`halo2/halo2.dll` and the 15 campaign maps (Ghidra 12.2 `re-projects/halo2`, `-noanalysis -readOnly`, own query script; `tools/shared/sigscan.py`;
own script-tree scan over `build_missions.Scenario.scripts()`; PE byte reads opened `rb`). No game launch, no write to the install, no fork code touched.
Scratch queries/outputs: session scratchpad `qa9/` (a.out, b.out, leg2.py, rd.py), not in the repo.

## Verdict
**GO** for 8.H2.9b (generator, apworld data, observe-only `skull claim` logging), **with M1 folded into the observe-only build**.
**NO-GO for 8.H2.9c (forcing + live checks) until M1 and M2 are resolved** (both need either a design change or the R1/R2 telemetry). No blockers.

## Confirmed (tried to disprove, held)
| Claim | Independent evidence |
|---|---|
| `skull_claim` 0x6ef410 `void(uint n)`, returns for n >= 15 | Decompile + disasm: `movsxd rsi,ecx; cmp esi,0xe; ja` at +0x9; HUD loop over 4 players, `0x6bd860(player, n)` only `if (n != 5)` (`cmp esi,5; jz` at 0x6ef4d6). |
| Only caller is eval 0x78b630 | XrefsTo 0x6ef410: one UNCONDITIONAL_CALL from 0x78b644; the 5 DATA refs are .pdata/unwind (also the "+18" refs). 0x78b630 is referenced only from the script table (0xb316f0) and unwind data. |
| Mask flow 0x38a00 -> `skull_set_active` 0x6ef3c0 -> byte array 0x15f25f0 | Decompile of 0x38a00: reads `*(u64*)(rcx+0x48)`, 35 conditional `0x6ef3c0(id,1)`; every bit->id pair of Appendix A matches (checked all 35; bits 8/35/36 absent). Only caller of 0x38a00 is 0x39ce0 (+0x39dd9), which passes the global settings copy 0x1a840a0. |
| `skull_set_active` is the only per-id writer | XrefsTo 0x15f25f0: writer 0x6ef3c0 (indexed store), bulk zero in `skull_reset` 0x6efc80; readers 0x6eef70, 0x6ef960, 0x6efc80. Callers of 0x6ef3c0: 0x38a00 (35x), 0x523a0 (1x), 0x68fd00 (13x). |
| claim n == engine id (n 0..14) | `claim_notify` 0x6bd860 switch n->host bit (0:9, 1:16, 2:1, 3:34, 4:11, 5:19, 6:4, 7:15, 8:3, 9:7, 10:29, 11:18, 12:23, 13:0, 14:32) composed with 0x38a00 bit->id gives n for every n. |
| 15 claim scripts, n = 0..14 once, 03a has two | Own scan: every map's `ice_cream_flavor_stock` node, its literal arg and owning script match section 1 exactly (00a has none). |
| **7 Legendary-only** | Own scan of script-reference nodes: `difficulty_legendary` is called by `icecream` (01a, n14), `ice_cream_check` (01b, n3), `e5b_main` (03a, creates the n5 object; claim script `e5b_inf0_main` itself has no test), `e18_key` (03b, n9), `e10_key` (07b, n11; 08a, n7), `e11_key` (08b, n8). The other 8 claim scripts call only `player0/1`. Matches the doc's list. |
| Signatures unique | `sigscan.py` on the installed dll: skull_claim, skull_apply_opts, skull_set_active, skull_active_query, claim_notify each hit exactly once at the stated RVA. |
| IDs vs ADR-004 / ADR-005 / constants | Locations `200000 + 1000n + 21/22` with n from `data/halo2/missions.json` (01a n2 ... 08b n15) give exactly the 15 IDs in 5.1; chapters use B+11..B+15 (max 5 chapters per mission in missions.json), so no overlap. Items `92000 + bit` (92000..92037) do not collide with CE disablers `SKULL_OFFSET + i + 1` = 90001..90023 (`items.py`), effects `80000 + game*1000 + k` (CE 81001..81199, H2 would be 82xxx), or location space (>= 100000, `game_progress.h:43-45`). |
| Hook prologues are MinHook-safe | 0x6ef410 `push rsi; sub rsp,0x50` (6 B, no RIP operand), 0x38a00 `push rbx; sub rsp,0x20` (6 B), 0x6ef3c0 `mov [rsp+8],rbx` (5 B). No internal branch targets the first 18 bytes of 0x6ef410 (flow scan). |

## Major
**M1. IWHBYD (engine id 5) has a second, code-level unlock path that bypasses `skull_claim`; the doc misses it and calls `skull_claim` "every pickup ... and nothing else".**
`claim_notify` 0x6bd860 has a second caller, **0x73dd30** (vtable entry at 0xb0d750; xref list in qa9/b.out). 0x73dd30 handles an event of type 4,
looks up an object's tag, and if it is `objects\weapons\multiplayer\ball\head` or `head_sp` **at position (-527.9925, -608.2912, 3.5003)** (doubles at RVA
0xb1a928/0xb1a930/0xb1a8f8, tolerance 0.001 at 0xb15eb8, read from the dll bytes) it calls `claim_notify(player, 5)` for every local player and then
`param_1->vtbl[+0x10](param_1, 0)` (H: unregisters itself). That position is the 03a `key` #41 placement (the n 5 skull). Together with the `if (n != 5)` guard in
`skull_claim`, this says MCC deliberately moved the IWHBYD profile unlock out of the script path. Consequences:
- Whether hs `ice_cream_flavor_stock 5` (and so `skull_claim(5)`) still fires on pickup in MCC is now genuinely uncertain (R), so location 204021 may never be sent
  if only 0x6ef410 is hooked.
- Event type 4 could be object creation rather than pickup (H, not decided statically); if so MCC "unlocks" IWHBYD when the skull **spawns** (Legendary, `e5b_main`),
  and a hook there would award the check too early.
Fix before 8.H2.9c: correct sections 0.2, 2 and 3 ("Claim n = 5 does not notify the host" is only true for the script path); in the observe-only build log both
`skull_claim n` and `claim_notify(player, n)` with its return address (0x6ef50b vs 0x73de5e), and add an R item "for IWHBYD, which of the two fires, and on spawn or on pickup".
Design default: source 204021 from whichever fires on pickup; keep the other as log only.

**M2. Forcing a skull OFF by rewriting the mask (T2) cannot clear a skull that is already set in the array; the doc's T2/T3 do not handle stale state.**
`skull_apply_opts` only ever writes 1. The array 0x15f25f0 is zeroed only by `skull_reset` 0x6efc80, whose only code caller is `SetActiveSkulls` 0x523a0
(xrefs in qa9/b.out), plus DLL load (BSS). Game init 0x6ef070 (subsystem table entry 0xb140e8) clears the "previous state" mirror 0x15f2858 but not the array.
So if halo2.dll stays loaded across two starts (R) and nothing calls `SetActiveSkulls` in between, a skull that was ON in the previous start stays ON whatever T2
writes into `+0x48`, and T3 cannot help because nobody calls `skull_set_active(id, 0)`. Fix in the 8.H2.9c design: after the original 0x38a00 returns, call
`skull_set_active(id, 0)` for every forced-off engine id (value 0 bypasses the refusal gate entirely, see m3), and log `skull_active[0..34]` at every start (add to R2).
Also note `0x39ce0` (and therefore 0x38a00) has **two** entry points, 0x3ad70 and 0x53e90 (the latter creates `h2a2_main`); R2 should record which one runs.

## minor
- m1. Wording: 0x38a00's single caller 0x39ce0 is called from 0x3ad70 and 0x53e90 (two "start" paths), not one "engine slot 2". No effect on the hook.
- m2. Section 3 lists `claim_notify` 0x6bd860 as an optional "redundant source"; with two callers it is not redundant (M1). Do not use it as a skull-agnostic signal without the return address.
- m3. R3 is largely settled statically (upgrade to H): the refusal in `skull_set_active` needs `0x6a6c60()` (game options pointer `*0xe80a78` non-null and non-empty)
  **and** `0x6a63b0()` = `*(int*)(opts+8) == 2`; the sibling `0x6a6310()` = `== 1` is what `skull_active_query` uses to bypass the mask, and `0x68fd00` (MP variant skulls)
  is gated on `== 2`. So the allowed-mask refusal is multiplayer-only; in a campaign start every id 0..34 sticks (R only for a stale MP options pointer at 0x38a00 time).
- m4. T2 rewrites the engine's global settings copy (0x1a840a0 + 0x48), so the change persists for that engine instance. No other direct reader of 0x1a840e8 was found
  (XrefsTo empty), but MCC may read its own copy for scoring/achievements; keep that in the R list.
- m5. Items `92000 + bit` start at x000 while CE disablers start at +1 (90001). No collision; record the 9g000 block reservation (game g >= 2, CE legacy 90001..90023) in
  ADR-004 or a new ADR when 8.H2.9b freezes the table, so H3+ do not improvise.
- m6. IWHBYD name for bit 19 is H as stated; the n 5 <-> bit 19 <-> 03a `key` link is now V by code (0x73dd30 position + `claim_notify(.,5)` -> host id 0x13).

## Hook-safety summary for later DLL work
Safe as specified: detour 0x6ef410 (register arg only, call original), 0x38a00 (validate rcx, `__try`), 0x6ef3c0. Unsafe as specified: relying on 0x6ef410 alone for IWHBYD (M1)
and relying on the mask edit alone for forced-off (M2).
