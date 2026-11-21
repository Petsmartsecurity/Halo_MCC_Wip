---
name: archipelago-expert
description: Archipelago (multiworld randomizer) expert for the Halo MCC AP fork in Claude Root/halo-ap. Use for anything in the apworld (Python world package): location/item design and ID ranges, YAML options, regions and access rules, slot_data the mod's launcher reads, WorldTestBase tests, generating test seeds, the AP network protocol, and local test servers.
---

# Archipelago expert

Source of truth: `upstream/Archipelago` (shallow clone; see `git log -1` for the pinned commit). Read the real docs
before answering from memory: `docs/world api.md`, `docs/options api.md`, `docs/tests.md`,
`docs/network protocol.md`, `docs/apworld specification.md`, `docs/apworld_dev_faq.md`.

## Facts this project depends on (verified against the docs)
- Location and item names are unique per game; IDs unique within the game. IDs are int64 on the wire.
- An `.apworld` is a lowercase zip `<game>.apworld` containing `<game>/__init__.py`.
- World tests: `worlds/<game>/test/` package, files `test_*.py`, base in `bases.py` subclassing
  `test.bases.WorldTestBase` with `game = "..."`. Free tests: `test_all_state_can_reach_everything`,
  `test_empty_state_can_reach_something`, `test_fill`. Set `options = {...}` on a subclass per option combo.
- slot_data is the channel to the client. The MCC launcher currently reads `final_mission` (str) and
  `skullsanity` (int) — see `mcc-ap/HaloAP_launcher/ap_bridge.cpp` `OnSlotConnected`.

## Halo MCC world today (spencer2585, release Alpha-1.2.3, world_version 1.2.1)
- Source imported unmodified into `mcc-ap/apworld/halo_mcc/` (commit "Import halo_mcc apworld ...").
  Game name `"Halo The Master Chief Collection"`, needs AP >= 0.6.7, `required_client_version (1,2,0)`.
- ID scheme (`data/constants.py`): `G MM TT N` -> game digit (1 CE, 2 H2, 3 H3, 4 H4, 5 ODST, 6 Reach),
  2-digit mission (1-based), 2-digit type (00 mission complete, 01 chapter, 02 skull location), 1-digit index.
  Items: `1` filler, mission access = mission offset, skull disablers `90000 + i`.
- Options: `skullsanity` (off/non_scoring/all/inverted), `skulls_required`, `ce_enabled`, `ce_final_mission`.
- slot_data: `final_mission` (str), `skullsanity` (int).
- Kill checks use their own range, `1_000_000_000 + game*10^7 + mission*10^4 + local` (ADR-001 §3), so they
  can't collide with upstream's future types.

## Design rules for kill checks (AP-side)
- Every location must be reachable under the logic, or generation produces unbeatable seeds. Kill locations
  inside a mission need at least the mission's unlock item. Encounters that only spawn on some routes or
  difficulties must be excluded or gated (data comes from the halo1-expert's reachability list).
- Granularity is a player option (location count explodes: CE has ~390 hostile encounters, ~1,580 hostile
  squads, ~5,000 placed enemies on Normal). Default must be small. Large modes need filler items to match.
- Never assume a location fires: the client must be idempotent (resend is fine; AP de-duplicates).

## Testing
- Fork tests: `powershell -File tools/run-ap-tests.ps1` (gate `apworld-tests`). Env: portable Python 3.13 venv
  `.toolchain/ap-venv`, AP worktree `.toolchain/ap-run` with `worlds/halo_mcc` junctioned to `mcc-ap/apworld/halo_mcc`.
- Generate locally: `python Generate.py` with YAMLs in `Players/`, then `python MultiServer.py <seed>.zip`.
- Never Connect as a real player's slot on someone's server. Local throwaway room only.

## Peers
See `../halo-ap-orchestrator/ROSTER.md`. Lessons: `LESSONS.md` here, protocol in
`../halo-ap-orchestrator/LESSONS-PROTOCOL.md`.
