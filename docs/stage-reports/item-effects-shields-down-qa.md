# QA: Shields Down damage hit (2026-11-25)

Scope: mcc-ap 29e95c6 (`effect_table.h` 81101) and halo-ap 665bbeb (gate `effect-commands`, tests, ADR-005, stage report `item-effects-shields-down.md`).
Method: Ghidra `re-projects/halo1` (`-noanalysis -readOnly`), raw `rb` reads of halo1.dll and the 10 campaign maps, gate run + mutations in scratch. No game run, no MCC writes, no repo edits besides this file.

**Verdict: NO-GO for packaging.** The new 81101 command cannot compile in any of the 10 missions, so Shields Down becomes a no-op (worse than before) and the trap is consumed (acked before the post).

## Blocker
**B1. `"weapons\assault rifle\bullet"` is "not a loaded tag" for the runtime HS compiler in all 10 maps (V).**
- HS type parser table at RVA 0x18a4090 (8 bytes per type): types 0x18..0x1f (sound .. object_definition, incl. 0x1a damage) all use 0xbfafe8.
- 0xbfafe8, when a scenario is loaded (`DAT_181b860a8 != -1`, the in-mission branch also used by 0xbf86e4), only searches the **scenario `references` block** (scenario +0x4b4 count / +0x4b8 data, 0x28-byte entries, tag index at +0x24; matches Invader `Scenario.references`). Exact `strcmp` on the name, then a group check (0xbfaf94). No match -> `"not a loaded tag"` -> compile returns -1. There is no fallback to the global tag array.
- Scenario `references` of each map (read here): the bullet tag is **missing in all 10**. jpt! entries that exist: a10 `levels\a10\devices\shield charge\zapper`; a30 `shock explosion`; b30/d40 `guaranteed explosion of doom`; c20/c40 `guaranteed plummet to untimely death`; c40 `pulsegenerator`; d40 `oven heat`; a50, b40, c10, d20 none. So no single safe jpt! tag is usable via HS in every map.
- Consequence: 0xb21470 compile fails -> 0xb20cdc prints the error to the game console; nothing runs. `begin` is compiled as one unit, so the `object_set_shield 0` half is lost too. `PostHaloScript` still returns true (it only pushes the line), and 81101 is a trap, acked before the post (effects.cpp), so the item is gone with no effect and no retry.
- The stage report's "tag exists in all 10 maps" check (jpt! in the tag array) is true but is the wrong condition. Its own R item ("that the compile of the quoted tag name works from the HS: channel") is the one that fails.

Fix options (pick one, then re-QA):
1. Revert 81101 to `(object_set_shield (list_get (players) 0) 0)` for packaging and move "keep shields down" to phase B (native write of the shield recharge/stun timer on the player unit), or
2. make Shields Down a short timed effect that re-posts `object_set_shield ... 0` (needs a queue change: today `Reassert` only re-posts a group's undo), or
3. any other HS route must avoid tag-reference arguments (all of 0x18..0x1f go through the same scenario-references lookup: `damage_new`, `effect_new` etc. share the problem).

## Major
**M1. The gate passes a command that cannot compile.** `check_damage_tags` checks "jpt! in the tag array" plus the tag's values; it must instead (or also) require the tag in each map's scenario `references` block (+0x4b4, group `jpt!`, name exact, lowercase). With that check the current table fails all 10 maps, which is the correct answer. The unit test `test_damage_tag_in_all_maps_and_small` needs the same condition.

## Minor
- **m1. Trap ack before a post whose compile can fail silently.** Pre-existing (item-effects-a m1), but B1 shows a whole effect class can be lost with no telemetry beyond the console. Phase B: read the compile result (0xb21470 returns 0 on a compile error; the post happens on the frame thread, so this needs the frame hook), or log the effect as "posted" not "applied".
- **m2. Stage report wording.** "Tag exists in all 10 maps" and ADR-005 "Tag: jpt! in all 10 maps ... (V)" should say what was verified (tag array) and record B1 so nobody re-tries a tag-ref HS argument.

## Verified OK (would hold once B1 is solved)
| Item | Result | Evidence |
|---|---|---|
| Escaping, C -> runtime | OK | C literal `\"weapons\\assault rifle\\bullet\"` = runtime `"weapons\assault rifle\bullet"`. `PostHaloScript` only does `snprintf("HS: %s")`; the command never crosses the pipe (table lives in the DLL). |
| Console wrapper 0xb21278 | OK | cuts at the first `;` (none), trims whitespace, copies <= 0x3ff chars (command is ~120), counts top-level parens ignoring quotes (no parens inside the string; one top-level form, so no extra `(begin ...)` wrap), then **lowercases A-Z** (0xa9d848): all text is already lowercase. |
| String tokenizer 0xbf9dcc | OK | scans to the next `"`; no escape processing, so backslashes and spaces inside the quotes are literal. |
| `begin` | OK | script entry ret type 3 (passthrough), 0 fixed params (special form); the wrapper itself emits `(begin %s)`. |
| `damage_object` signature | OK | entry: ret 4 void, params [0x1a damage, 0x25 object]; `(list_get (players) 0)` returns 0x25. |
| No player unit | OK | `list_get` on an empty list -> -1; 0xc58310 returns when the object is -1; `object_set_shield` also returns on -1 (item-effects-a). |
| Tag values | OK as reported | flat 10, no radius/aoe/stun/side effect/acceleration (stage report; not re-derived). |
| Dead / vehicle / cutscene | R | not reachable while B1 stands. If a damage route is found later: dead -> 0xc58310 does not check death (0xb9ea28 behaviour on a dead unit unverified); seated -> damage goes to the unit object (vehicle passthrough unverified); cinematics give no protection (10 points at most). Queue settle: traps wait 15 s after a mission load (`kTrapSettleMs`), so no hit during the load or the first seconds. |

## Gate check
- Real table: `effect-commands: 7 effects, 13 script names checked, 0 problems` (passes, see M1). `tests/test_effect_ids_agree.py`: 11 OK.
- Scratch mutations of the 81101 tag (pistol bullet, typo, uppercase, `/` separators, frag explosion, c40's `pulsegenerator`): all FAIL on the allowlist (rc 1). So the gate does catch a tag other than the pinned one; it does not catch that the pinned one is unusable.
