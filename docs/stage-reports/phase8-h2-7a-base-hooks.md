# Stage report 8.H2.7a: static RE of halo2.dll for the base hooks

Date 2026-11-22. Deliverable: `docs/research/h2-base-hooks.md` (all answers, confidence tags, queries, signatures, runtime checklist).
Nothing was committed; no file in `mcc-ap/`, the MCC install or `easyanticheat/` was touched; no game process, no network.

## Method
Ghidra project `re-projects/halo2` (`-noanalysis -readOnly`, one query at a time), read-only Python over `halo2.dll` and the 15 campaign maps
(`tools/h2/maplib.py`), `tools/shared/ghidra_sig.ps1` + `sigscan` logic for signatures. Scratch scripts only in the session scratchpad.

## Results (details and evidence in the doc)
1. Mission load: `game_start_for_map` 0x37080 `(game_options*)`; options hold mode (+0), legacy map id (+0xA4), UTF-16 name/path (+0xA8), difficulty (+0x2BE, H).
   Second source: cache header global (ptr 0x15e4b50, name +0xB0), anchored on a RIP operand of 0x6c9970. Map id table at 0xb16980 matches Halo2.json.
2. Mission complete: `game_won` -> 0x6a7ad0 -> 0x356e0, payload once per `game_start` (flag +0x1818). All 15 maps call `game_won`; `game_lost` unused; 06b has six unreferenced `tele_*` copies.
3. Engine object: CE scan finds global 0x1e8cfa0, but it is a forwarding wrapper. Slot 3 / 9 semantics equal halo1.dll; real functions 0x3a2d0 `(msg, ctx)` and 0x3ae20 (string, `HS: `/`MPBOT: ` commands, not level load). Ids 0/1/0xD behave as in CE (2 and 0xD identical).
4. Chapter title: 0x6f5280 `(ushort index)`; index = Cutscene Titles block index (V on all maps); the delayed variant is unused.
5. Difficulty: `*(short*)(*0xe80a78 + 0x2c6)`; enum order H.
6. 13 signatures, each unique at its RVA (section 7 of the doc), with ABI/size/prologue/thread notes.
7. 12-item runtime checklist for the observe-only build.

## Corrections to earlier docs
- `h2-kill-path.md` section 8 said no readable mission name was found: it exists (cache header, 2.3 of the new doc). "0x356e0 notifies MCC" there was H; it is still H.
- The CE doc comment "slot 9 = level load" does not hold for H2 (and is probably wrong for CE).

## Not verified (honest list)
Thread identities, how MCC learns of completion, behaviour on revert/restart/rally point/co-op, meaning of +0x2BE values, vtable length past slot 12, whether MCC ever calls slot 9.
All are in the checklist. No C++ was written or built.

## Tooling findings
`Decompile.java` aborts at the first function calling an import (drops later output); `ghidra_query.ps1`/analyzeHeadless .bat splits args on `;` and expands `%` (use `+` as a separator in custom scripts).
`ghidra_sig.ps1` takes ~5 min (full import of halo2.dll). Not changed here (shared tool).
