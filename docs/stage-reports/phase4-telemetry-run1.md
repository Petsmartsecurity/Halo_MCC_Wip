# Phase 4 telemetry, run 1 (2026-11-21)

Logs: `data/h1/telemetry/haloap_telemetry_20261121-*.jsonl`. Played: a10 (complete), b40 (about half, then the player
quit MCC on purpose). a30 loaded twice with no AI events. Reachability: `data/h1/reachability.json`
(seen 178, partial 44, not_seen 268, untested 1388).

Tool fix from this run: `reachability.py` voided any mission whose pipe dropped before `mission_end`, so quitting
mid-mission threw away b40. A drop that is the log's last event is now a quit and keeps the partial data; a drop
followed by more lines in the same log still voids the mission. Test added.

| Question | Result |
|---|---|
| One event per death? | Yes. 91 repeat deaths of the same actor handle within a gen, all 13.7 s to 354 s apart: checkpoint reverts replaying the same actor (same handle). None under 1 s, so no double-fire. Dedup by handle per mission load is correct. |
| Hook thread | One thread id per MCC process. |
| Unreadable fields | None (no `ah` 0xffffffff, no enc -1). |
| Kill flags | 507 normal, 22 scripted (0x20), 3 silent (0x40) deaths. |
| Kills (hostile catalog squads, unique) | a10 113, b40 230. Friendly kills land in non-catalog squads and are excluded. |
| Vehicles | Deaths of drivers and splatter victims are logged as ordinary deaths with full fields; the log cannot tell them apart from foot kills. No missing or malformed events. |
| Erase | a10: 15 erases, 9 in hostile catalog squads (6 grunt, 3 elite), 8 of them in one burst at a zone change (encounters 7, 8, 29). b40: 11 erases, all in non-hostile squads; skipped b40 enemies were not erased. No actor both died and was erased. |

Decision: the user chose to count erased hostile enemies as kills (QUESTIONS #9, ADR-003 amendment). Implemented
in the launcher KillTracker and `reachability.py`, with tests.
