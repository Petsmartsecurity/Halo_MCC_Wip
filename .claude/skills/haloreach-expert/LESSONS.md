# Halo: Reach lessons

- 2026-12-05 (crash): a C++ detour on a small directly-called function can corrupt the caller's volatile registers (R10 here).
  Symptom: crashes far from our code, no HaloAP frame on the stack, non-deterministic. Fix pattern: hook the HS evaluate (reached
  through the HS function table) or a large function; run `check_hook_callers.py` with the candidate as `--extra` first.
- 2026-12-05: two different crash sites in one evening still pointed at one cause; parse the dump (minidump reader in a scratch
  script: exception record, registers, stack scan for module addresses) before guessing driver bugs.
- 2026-12-06: the user's mission names matter: the second "Tip of the Spear" crash was actually re-starting ONI Sword Base.
  Ask, or check the telemetry `change`/`start` lines, before building a theory on the mission.
- Observe telemetry is enough to verify Reach behaviour: change/start/revert/restart/won/title/segment lines per load.
- The 10 Reach missions + extras make the CE mission-select alloc heuristic unsafe; 8.UI must find Reach's own row builder.
