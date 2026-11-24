# Stage report: CE per-enemy checks research

Output: `docs/research/h1-per-enemy-checks.md` (no mod, data or tool changes; `run_counts.py` not added because `tools/h1/kill_basis.py` / `data/h1/kill_basis.json` already hold per-run counts).
Findings: per-enemy identity is infeasible (location/variant chosen from the shared game RNG, scripts migrate/add actors, route decides which squads spawn); spawn count per place event is deterministic (Easy=Normal, Heroic=(normal+insane)/2, Legendary=insane; no respawn in the campaign).
Recommendation: keep kill milestones; cap = 80% of min(per-squad min over difficulties, observed complete run): a10 100, a30 109, a50 244, b30 115, b40 307, c10 135, c20 248, c40 303, d20 251, d40 148 (1,960 total).
Gaps: no Heroic/Legendary telemetry, no spawn-origin hook, mid-mission starts undetectable. Engine RVAs: 0xbe0d54, 0xbe272c, 0xbe0a3c, 0xbe28f0, 0xc0218c.
