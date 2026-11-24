# halo2-expert lessons

## 2026-11-21 - zlib wrapper vs raw deflate
- Symptom: decompressing the chunk at 0x380 failed with "invalid stored block lengths" using wbits=-15.
- Root cause: chunks are zlib-wrapped (header bytes 28 15), not raw deflate; a quick probe with wbits 15 had already succeeded and I misread its label.
- Fix: use wbits=15 (scratch h2img.py; to be productised in tools/h2/maplib.py).
- Rule: probe all of raw/zlib/gzip and print which one matched before building on it.

## 2026-11-21 - sequential chunk parse silently misses stored chunks
- Symptom: 07a, 06b, 08a stopped after ~500 chunks at an "incorrect header check".
- Root cause: the file mixes zlib chunks with stored chunks (negative size in the EOF chunk table); walking the stream sequentially cannot tell them apart.
- Fix: read the EOF chunk table and treat size<0 as stored.
- Rule: reconstruct from the index table and assert the result length equals the header's size field for every map.

## 2026-11-21 - hand-computed hex-to-decimal in a report was wrong twice
- Symptom: two decompressed sizes in the draft report did not match their hex.
- Fix: corrected in docs/research/h2-scoping.md. Rule: generate numbers in tables by script, don't convert by hand.

## 2026-11-22 - stored-chunk layout: Reclaimer vs our reader disagree by 2 bytes
- Symptom: Reclaimer MccCompressedCacheStream.cs:56 does `chunkAddress += 2` for negative-size chunks; our table shows the next chunk at offset+|size| with no 2-byte header.
- Root cause: unknown - open. Counts/size tests pass on 06b/07a/08a either way (they do not read the stored chunk's bytes).
- Fix: reader uses offset with no skip; flagged in report.
- Rule: a size/count golden test does not prove the content of a stored chunk; compare its bytes against another source (e.g. Ghidra/Mod Tools) before relying on tags inside it.

## 2026-11-22 - two tools named maplib collide in the shared unittest process
- Symptom: gate unit-tests failed in test_h1_enum: `cannot import name 'H1Map' from 'maplib' (tools/h2/maplib.py)`.
- Root cause: both tests did sys.path.insert + `import maplib`; sys.modules cached whichever loaded first.
- Fix: tests/test_h2_maplib.py loads the file via importlib under the name `h2_maplib`.
- Rule: run the full unittest discover (the gate), not just the new test module, before calling a test done; never import a per-game tool by a generic module name.

## 2026-11-22 - nested reflexive offsets are relative to the index start, like top-level ones
- Symptom: starting-location elements read as garbage (random int16s) in the first probe.
- Root cause: I used the raw `{count, offset}` offset of the nested block without adding `index_off`.
- Fix: `Mission.block()` in tools/h2/enum_actors.py adds `m.index_off` for every reflexive, nested or not.
- Rule: every `{count, offset}` in an H2 tag needs index_off added; verify with a real name/stringid, not just a count.

## 2026-11-22 - "no team" is data, not an error (squads with no character)
- Symptom: 59 squads (13 with counts > 0) have character/vehicle index -1 on the squad and all locations, so no team resolves.
- Root cause: separators ("=== EXT A ==="), placeholders, and squads whose actors are assigned by script.
- Fix: class `unknown` with an explanatory note; the test requires a note for every unknown squad.
- Rule: never default an unresolved team to hostile or friendly; carry it as unknown until a script/telemetry source decides.

## 2026-11-22 - hostility is relative to the player's hero (orchestrator review)
- Symptom: 04a had 26 covenant squads marked hostile; in Arbiter missions Spec Ops elites/grunts fight beside the player.
- Root cause: the first rule used one absolute hostile-team list for all 15 maps.
- Fix: per-map hero table (ARBITER_MAPS) + per-hero team sets in tools/h2/enum_actors.py; `player_hero`/`player_team` in the JSON; tests pin the table and 01b/04a spot checks.
- Rule: "hostile" is always relative to a side; record which side next to the result and test one mission of each kind.
## 2026-11-22 — (cross-post from halo1-expert) Do not count kills by the squad at death time
- Halo 2 uses the same scripting model (`ai_migrate`-style moves into other squads, empty destination squads), so a
  kill attributed by the (encounter, squad) an actor dies in will drop migrated actors. When H2 kill checks are
  designed, count by actor variant/character hostility from map data and add origin tracking before any squad check.
  See CE LESSONS and ADR-003 amendment 2.

## 2026-11-22 - the "died" argument of actor_delete does not mean kill
- Symptom: first read of 0x623490 suggested its second parameter (1) marked a real death.
- Root cause: erase paths (ai_erase etc.) call actor_died 0x624b20, which passes 1 too; only the caller context differs.
- Fix: doc h2-kill-path.md section 5 uses "inside unit_die 0x8f6a90" as the kill discriminator (H, R to confirm).
- Rule: before trusting a flag argument as the kill/erase switch, list every caller of the function that sets it (XrefsTo).

## 2026-11-22 - the unit object's squad field is current, not origin
- Symptom: unit+0x3e8 looked like an origin-squad record.
- Root cause: 0x637b20 rewrites it on ai_migrate; only the starting-location name (+0x3f0) survives, and it is generic.
- Fix: origin must be captured by hooking spawn (0x639c70); noted in the doc.
- Rule: "stored at spawn" is not "never updated"; check the writers of the field.

## 2026-11-22 - I read a conditional call as unconditional (ai_kill skip_detach) and called it V
- Symptom: QA M2: "ai_kill never reaches actor_died" was stated V, but 0x624990 only calls actor_delete when its third arg is 0.
- Root cause: I read `if (param_3 == 0 && (actor_delete(...), x))` as a plain call and never listed the callers' third argument.
- Fix: doc 5.3 lists all six callers with (silent, skip); SKILL.md reworded.
- Rule: when a decompile shows an `&&`/`if` around a call, quote the condition in the claim and tabulate every caller's arguments before writing V.

## 2026-11-22 - a flag with many setters is not a marker (unit+0x10a 0x20/0x40)
- Symptom: QA M1: board-kills, delayed death, per-tick out-of-world kills and biped_ragdoll also set the bits.
- Root cause: I listed the script setters only; I had seen 0x8fedd0 in my own scan and did not reconcile it.
- Fix: setter table in doc 5.3; the flag is telemetry only; script kills must be detected positively at the evaluators.
- Rule: before using a field as a discriminator, enumerate all writers (instruction scan for the displacement) and decide on the full set.

## 2026-11-22 - erase-caller lists must come from XrefsTo plus the tick loops
- Symptom: QA M3: 0x625120 (deferred ai_erase via actor+0xd, swarm cleanup) was in my XrefsTo output but in none of my lists.
- Root cause: I summarised from memory of the decompiles instead of the XrefsTo list.
- Fix: seven-row table in doc 5.2.
- Rule: derive "all callers" lists mechanically from the XrefsTo output and tick each one off.

## 2026-11-22 - Decompile.java silently drops output after an import call
- Symptom: a multi-function query printed only the first function.
- Root cause: `callee.getEntryPoint().subtract(base)` throws for EXTERNAL callees (e.g. 0x3ae20 calls `_strdup`), aborting the script.
- Fix: query such functions singly (output before the abort is complete); a robust variant lives in the scratchpad, shared tool not changed.
- Rule: if a list query returns fewer functions than asked, rerun them one by one before concluding anything.

## 2026-11-22 - analyzeHeadless .bat mangles `;` and `%` in script args
- Symptom: only the first of several `;`-joined commands ran; `%s%s%s.map` searched nothing.
- Root cause: cmd.exe argument splitting and percent expansion.
- Rule: separate args with `+`/`:`, never search format strings through the .bat; use Python on the file bytes instead.
## 2026-11-24 - skulls are not named "skull"; raw string offsets are not RVAs
- Symptom: searching tags, objects and scripts for "skull" found nothing; XrefsTo on a string's file offset returned 0 xrefs.
- Root cause: Bungie's internal name is "ice cream flavor" (hs `ice_cream_flavor_stock`), the object is the Oddball weapon `ball\head_sp`; `.rdata` file offset + 0x1200 = RVA.
- Rule: find a collectible by its script function and weapon palette, not its player-facing name; convert file offsets through the section table before any Ghidra xref.

## 2026-11-24 - heredoc edits mangle backslashes in tool-written files
- Symptom: a `python - <<EOF` edit of a .ps1 / .py wrote a TAB and \x08 where `\t` and `\b` were meant (run-gates.ps1 lines, a regex), and a quoted C++ string lost its escapes.
- Root cause: the edit text sat in a non-raw Python string inside a heredoc, so `\t`, `\b`, `\n` were interpreted.
- Fix: removed the garbled lines and redid them with the Edit tool; `chr(92)` where code needs a literal backslash.
- Rule: any line containing a backslash goes through the Edit/Write tools, never a heredoc (already a hard rule in the brief; I broke it once and caught it by reading the diff).
