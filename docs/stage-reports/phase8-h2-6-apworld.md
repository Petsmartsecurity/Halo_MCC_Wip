# Phase 8 H2.6 - Halo 2 missions table and apworld support (8.H2.6a + 8.H2.6b)

## What changed
- `tools/h2/build_missions.py` -> `data/halo2/missions.json` (byte-identical regeneration; `python -I tools/h2/build_missions.py "<MCC>" data/halo2/missions.json [--check]`). Test `tests/test_h2_missions.py` (pure well-formedness + golden that skips without the MCC install).
- `tools/h2/gen_apworld_missions.py` -> `mcc-ap/apworld/halo_mcc/data/halo2_location_data.py` (gate `h2-missions`, `--check`; test `tests/test_gen_apworld_missions.py`). REGISTRY.md has both tools.
- apworld: `levels.py` appends the 14 playable H2 missions to `LEVEL_DATA` (game "H2"); options `h2_enabled` (default off), `h2_final_mission` (values = MCC number 2..15, `random_choice` = 16, default 15 The Great Journey); `generate_early/regions/items/locations/rules/goal` are per enabled game; `constants.H2_OFFSET`.
- slot_data: old keys untouched; added `ce_enabled`, `h2_enabled`, `h2_final_mission` (name or ""). `final_mission` is "" when CE is off.
- Fixes that were needed for "CE disabled works": regions/items/rules/skull items ignored `ce_enabled`; `generate_early` raised NameError (`skull_list`) with CE off and skullsanity=all. No game enabled -> `OptionError`.
- RNG order: CE final (if random), H2 final (if random), then one starting mission drawn from every enabled game's non-final missions, CE first. With H2 off this is exactly the old draw sequence.

## Source facts (how the data is read; all verified on the 15 maps, read-only)
- Missions: MCC `data/BuiltInData/Halo2.json` `CampaignMaps` (comment-stripped); names from `BuiltInMapId` (plain title case gives all 15 expected names).
- Titles: scnr+0x1F0 (0x24 B): name stringid +0 (resolved through header string table), justification +0xC, font +0xE. Chapter titles use font 9 (Subtitle), captions font 2 (Title).
- Text: scnr+0x200 tagref -> `unic` tag (`ui\chapter_titles\<map>`); its +0x10 holds per language {i16 start, i16 count}; strings are entries start.. of the map's global English table (matg+0x190, {count,size,index off,data off}, index = {stringid,offset}, absolute image offsets). All used titles resolved (source `unic`); no fallback to a humanized stringid was needed for any chapter (only the blank unused `title_gun_alt` uses it, and it is excluded).
- Scripts: expression table scnr+0x238 (0x14 B nodes), script string data +0x1B0, scripts +0x1B8. `cinematic_set_title` (and `_delayed`) found by function-name string; the argument node (value type 0x10) holds the title index. Owner script by walking each script's tree; a script is "reachable" if startup/continuous, or woken (type-9/value-type-10 node, value = script index) or called (type-10 node, opcode = script index) by a reachable script (fixpoint).

## Chapters per mission (k = stable chapter number, ids B+10+k)
- **1 The Heretic** (`00a_introduction`, legacy 1, id base 201000, cutscene: no Access/checks)
  - excluded idx 0 "COVENANT HOLY CITY, HIGH CHARITY|nNINTH AGE OF RECLAMATION": caption: cutscene location/date text (font Title Font, not the Subtitle Font chapter titles use)
  - excluded idx 1 "EARTH DEFENSE PLATFORM, CAIRO|n10.20.2552 (MILITARY CALENDAR)": caption: cutscene location/date text (font Title Font, not the Subtitle Font chapter titles use)
- **2 The Armory** (`01a_tutorial`, legacy 101, id base 202000)
  - 1. One Size Fits All (title_index 0)
- **3 Cairo Station** (`01b_spacestation`, legacy 105, id base 203000)
  - 1. Home Field Advantage (title_index 0)
  - 2. Priority Shift (title_index 1)
  - 3. Authorized Personnel Only (title_index 2)
  - 4. Return to Sender (title_index 3)
  - excluded idx 4 "Title Gun Alt": blank: no English text
- **4 Outskirts** (`03a_oldmombasa`, legacy 301, id base 204000)
  - 1. They'll Regret That Too (title_index 0)
  - 2. A Day At The Beach (title_index 1)
  - 3. Speed Zone Ahead (title_index 2)
- **5 Metropolis** (`03b_newmombasa`, legacy 305, id base 205000)
  - 1. Ladies Like Armor-Plating (title_index 0; also [1, 2] by difficulty)
  - 2. This Town Ain't Big Enough for Both of Us (title_index 3)
  - 3. Field Expedient (title_index 4)
  - excluded idx 1 "Ladies Like Grinding Treads": variant: shown by the same script as title 0 (difficulty variant)
  - excluded idx 2 "Ladies Like Superior Firepower": variant: shown by the same script as title 0 (difficulty variant)
- **6 The Arbiter** (`04a_gasgiant`, legacy 401, id base 206000)
  - 1. A Whisper in the Storm (title_index 0)
  - 2. To the Hunt (title_index 1)
- **7 The Oracle** (`04b_floodlab`, legacy 405, id base 207000)
  - 1. Juggernaut (title_index 0)
  - 2. Hey, Watch This! (title_index 1)
  - 3. Dead or Alive...Actually, Just Dead (title_index 2)
- **8 Delta Halo** (`05a_deltaapproach`, legacy 501, id base 208000)
  - 1. Helljumpers (title_index 0)
  - 2. You Break It, You Buy It (title_index 1)
  - 3. Off the Rock, Through the Bush, Nothing But Jackal (title_index 2)
- **9 Regret** (`05b_deltatowers`, legacy 505, id base 209000)
  - 1. Testament (title_index 0)
  - 2. One-Way Ticket (title_index 1)
  - 3. Sorry, Were You in the Middle of Something? (title_index 3)
  - excluded idx 2 "Pressure": unused: its script 05b_title1_alt is never started (no wake or call from any reachable script)
- **10 Sacred Icon** (`06a_sentinelwalls`, legacy 601, id base 210000)
  - 1. Uncomfortable Silence (title_index 0)
  - 2. Buyer's Remorse (title_index 1)
  - 3. 100,000 Year's War (title_index 2)
  - excluded idx 3 "COVENANT HOLY CITY, HIGH CHARITY|nSANCTUM OF THE HIERARCHS": caption: cutscene location/date text (font Title Font, not the Subtitle Font chapter titles use)
- **11 Quarantine Zone** (`06b_floodzone`, legacy 605, id base 211000)
  - 1. Objects in Mirror are Larger Than They Appear (title_index 0)
  - 2. Healthy Competition (title_index 1)
  - 3. Shooting Gallery (title_index 2)
  - 4. That Old, Familiar Feeling (title_index 3)
- **12 Gravemind** (`07a_highcharity`, legacy 701, id base 212000)
  - 1. Inside Job (title_index 0)
  - excluded idx 1 "You Can Thank Me Later": unused: its script chapter_thanks is never started (no wake or call from any reachable script)
  - excluded idx 2 "Grudge-Match": unused: its script chapter_grudge is never started (no wake or call from any reachable script)
  - excluded idx 3 "Turning in Their Graves": unused: its script chapter_graves is never started (no wake or call from any reachable script)
- **13 Uprising** (`08a_deltacliffs`, legacy 705, id base 213000)
  - 1. Oh, So That's How it Is (title_index 0)
  - 2. Step Aside, Let the Man Go Through (title_index 1)
  - 3. Fight Club (title_index 2)
- **14 High Charity** (`07b_forerunnership`, legacy 801, id base 214000)
  - 1. Cross-Purposes (title_index 0)
  - 2. Please, Make Yourself at Home (title_index 1)
  - 3. Sanctified (title_index 2)
  - 4. Once More, With Feeling (title_index 3)
- **15 The Great Journey** (`08b_deltacontrol`, legacy 805, id base 215000)
  - 1. Your Ass, My Size-24 Hoof (title_index 0)
  - 2. Backseat Driver (title_index 1)
  - 3. Delusions and Grandeur (title_index 2)

Totals: 40 chapter checks over 14 playable missions (max 4 per mission, limit 9).

## Evidence
- `powershell -File tools/run-gates.ps1`: all PASS (unit-tests, h2-missions new, apworld-tests 105 tests).
- CE regression: `test/ce_golden.json` captured from the unmodified code (10 option combos x 6 seeds = 60 generations: final/start/missions, item-pool hash, location hash (name, id, region, progress type), logic probe hash (reachability of every non-kill location/region for empty state, each single item, all items, all-but-one Access), next RNG value after pre_fill, hash of placements after fill, old slot_data values, beatability) plus the full old data package (3,311 locations). `test/test_ce_regression.py` replays and compares; also asserts the data package only grew. Capture was run twice with different PYTHONHASHSEED and was identical.
- New tests `test/test_halo2.py`: H2-only, both games, random finals (40 + 30 seeds with fill, beatable, no empty location), all 14 fixed finals, goal logic (every other Access needed; both finals needed), CE-off cleanliness (no CE regions/items/skulls/kills even with CE-only options), OptionError, data package (unique ids/names, ID formula, option independence, option values vs mission order). AP generic tests ids/items/locations/options/names/reachability: 32 OK.

## Uncertainties / notes
- 07a Gravemind: only chapter 1 "Inside Job" is wired. The scripts for titles 1-3 (`chapter_thanks/grudge/graves`) exist and show titles, but no compiled script wakes or calls them (checked all nodes, and the names appear nowhere else in the map). Static evidence only: they may be triggered some way not visible in script nodes. Excluded with a reason; re-enable after the observe-only H2 telemetry shows the chapter events (append-only: they would become k=2..4).
- 05b `title_2alt` "Pressure" (script `05b_title1_alt` never started) and 01b `title_gun_alt` (blank text, never shown) excluded. 03b has three per-difficulty titles in one script (`chapter_title0`): one chapter slot k=1 named after the Normal title; the DLL's title_index 0/1/2 must all map to k=1 (`variants` in the JSON).
- Captions in 00a (both titles) and 06a title 3 excluded; The Heretic carries no checks (ADR-004 decision 2).
- The "used" decision does not model difficulty/branch conditions inside a script, only reachability of the script.
- Other-engine quirks not fixed: `rules.py` unused `missions` list with a different name; `MCCItem` classification parses names by substrings "Access"/"Skull" (H2 names verified free of both); rolling real YAMLs: new options append to the dataclass, old options keep their order.
- `.claude/skills/archipelago-expert/LESSONS.md` not updated (outside the allowed edit list): lesson to add - a heredoc Python edit with a backslash string literal broke again while writing the map-script scanner (used the Write tool instead); and "CE off" crashed `generate_early` before this change.
- Locked-mission UI (8.H2.8) and H2 skulls/terminals remain out of scope (ADR-004 decision 4).

## After QA (2026-11-22, orchestrator)
- M2: slot_data `skullsanity` is 0 when CE is off. M3: `K_ORDER` freezes k, literal ID table in the test, released titles
  can't vanish. M1: launcher step 8.H2.7b.
- m2: golden recaptured from 702b51e with `has_beaten_game` in every probe and a 90%-cap case (66 cases; all 60 old cases equal
  apart from the extended probe hash). Both mutations QA slipped through are now caught (re-run). m3: `.gitattributes eol=lf`.
- m4/m5/n1: only `wake` starts a script, command scripts count as entry points, variants are whitelisted (03b). The chapter
  list came out unchanged. m1 (pre-existing CE logic) left as is.
