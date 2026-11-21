# Telemetry log format (Phase 4, Halo CE)

The telemetry DLL mode writes one JSON object per line to `haloap_telemetry_<yyyymmdd-hhmmss>.jsonl` next to the
launcher. Telemetry mode never sends checks. Copy the files into `data/h1/telemetry/` after a playthrough.

| `ev` | When | Fields |
|---|---|---|
| `session` | DLL start | `build` (MCC build tag), `dll` (mod version) |
| `mission_load` | a CE mission starts | `mission` (e.g. `a10`), `difficulty` (0 easy .. 3 legendary, if known) |
| `death` | actor_died, not inside actor_erase | `mission`, `enc`, `sq` (-1 if none), `variant` (tag index), `swarm` (bool), `scripted` (bool if known) |
| `erase` | actor_died inside actor_erase | same fields as `death` |
| `squad` | after a death/erase: that squad's counters | `mission`, `enc`, `sq`, `living`, `spawned` |
| `mission_end` | mission complete or quit | `mission`, `reason` (`won`/`quit`) |

Every line also has `t` (milliseconds since session start). Unknown fields are ignored by the tools, so the format
can grow.
