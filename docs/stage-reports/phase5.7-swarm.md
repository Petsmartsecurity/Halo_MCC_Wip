# Phase 5.7: log-only Flood infection-form (swarm) deaths

Research and decision: `docs/research/h1-kill-path.md` section 7. No AP check, tracker, location or goal changes.

- **Hook point:** unit_death 0xb04564 `void(u32 unit, char feign, p3, p4)` (rcx, dl, r8, r9; no stack args), detour gates on
  `feign == 0`, `t_eraseDepth == 0` and `obj+0x1FC != -1`. Hooking 0xc044c8 was rejected: its 3rd caller 0xbce76c (object deleted) is not a death.
  0xb04990 (co-op client copy) is not hooked.
- **DLL** (`kill_hook.cpp`): reads swarm actor enc/sq/variant/members (+0x14) and unit kill flags before the original (SEH on reads only), forwards
  rcx/rdx/r8/r9 untouched, then `snprintf` + `SendAsync` `SWARM: ...` (`kSwarmEventFormat` in `ai_event_format.h`). Installed after the kill hook,
  fail closed: missing signature or globals differing from actor_died's leave only the swarm hook off.
- **Launcher:** `ParseSwarmEvent` (strict), `TelemetryLog::Swarm` (`ev:"swarm"`, no squad line), `ap_bridge` routes SWARM to telemetry only; malformed -> `rejected`.
- **Tools:** `reachability.py` `fold()` skips swarm lines; `swarm_kills()` -> `_swarm_kills` {mission: runs/max/total/by_variant}. `ce_symbols.py` gained the `Unit` pattern
  and a rule that every `...FromUnit` global equals the `...FromDied` one; `ce_symbols.json` rewritten (`--write`).
- **Tests:** native (parser, round trip with the DLL format, telemetry line, SWARM never parses as KILL) and Python (fold ignores swarm, `swarm_kills`).
  The bridge itself has no native test: the routing is SWARM -> telemetry only, and `ParseAiEvent` rejects SWARM lines so they can never reach KillTracker.
- **Gates:** all PASS except `unit-tests`: `test_kill_by_actor` b40 expects 279, gets 663. Cause: a new log `haloap_telemetry_20261123-173143.jsonl` (18:52, before this
  step) in `data/h1/telemetry`; not related to swarm (no swarm lines exist yet). Needs the orchestrator to re-baseline.
- **Unverified at runtime** (no game run): see the R list in the research doc; the first Flood playtest checks them.
