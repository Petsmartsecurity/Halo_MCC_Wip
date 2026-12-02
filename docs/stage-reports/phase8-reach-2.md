# 8.REACH.2 - Reach actors and missions data (T1 tooling + data)

Built (read-only on the install; nothing under mcc-ap/, upstream/, re-projects/ touched; not committed)
- `tools/reach/enum_actors.py` -> `data/reach/actors.json` (12 maps): squad groups, squads, designer + templated cells, spawn points, character palette with team and source, hostility per the amended rule (`null_cov_*` covenant / `null_human_*` human by tag name; squad hostile if any character is; explicit squad team wins), per-difficulty counts as designer and designer+templated (flags 0 = all), `normal_hostile`, `legendary_hostile_est`, `hostile_by_difficulty`. `--check`.
- `tools/reach/build_missions.py` -> `data/reach/missions.json`: 12 MCC entries, names per #22, `pool` flag (false: Noble Actual, Credits, Lone Wolf under #22 A), chapters from reachable `f_hud_chapter` calls with locale text, `K_ORDER` frozen by (map, string name), duplicate pair `ct_corvette`/`ct_corvette_alt` = one chapter (#23). 28 chapter checks, 29 distinct titles.
- Tests `tests/test_reach_enum.py`, `tests/test_reach_missions.py` (golden + XML layout + scoping totals; skip without MCC). Gates `reach-actors`, `reach-missions-data` added to the `generated` group of `tools/run-gates.ps1`. REGISTRY rows added.
- `actors_common` NOT lifted (QUESTIONS #25b): Reach shares no code with H2/H3/ODST; no shared file touched, so their data is unchanged by construction (their golden tests still pass).

Deviations from the scoping doc
- Shipbreaker (m70 `ct_wall`) is statically unreachable: only a `sleep_forever` references its controller. Excluded, k=3 reserved (QUESTIONS #25a). The doc's 29 titles stand; 28 become checks.
- Scoping estimates reproduce exactly when difficulty flags are applied on Normal (flag-less sums are kept as `flagless_*`).

Hostile actors, Normal: found = actors.json `normal_hostile_designer / _designer_templated`; est = scoping doc section 2 (all equal)
| map | squads H/F/O/U | found | est |
|---|---|---|---|
| m10 | 87/28/5/0 | 214 / 391 | 214 / 391 |
| m20 | 106/39/0/0 | 226 / 332 | 226 / 332 |
| m30 | 152/6/3/2 | 421 / 759 | 421 / 759 |
| m35 | 126/30/0/0 | 290 / 502 | 290 / 502 |
| m45 | 117/47/0/10 | 317 / 408 | 317 / 408 |
| m50 | 157/88/0/0 | 297 / 506 | 297 / 506 |
| m52 | 138/57/0/1 | 254 / 508 | 254 / 508 |
| m60 | 198/27/0/14 | 488 / 952 | 488 / 952 |
| m70 | 121/29/0/7 | 284 / 346 | 284 / 346 |
| m70_bonus | 77/0/0/0 | 205 / 242 | 205 / 242 |
Open (R/K): per-difficulty scaling of counts; spawn point -> cell mapping; vehicle crew kill semantics.

## QA fixes (2026-12-02, after phase8-reach-2-qa.md)
- M1: templated cells duplicate designer cells (tested: `test_templated_cells_duplicate_designer_cells`, `totals.templated_duplicates_designer`, no templated-only squad). Scan basis = designer; `designer_templated` is a cross-check only. Stated in actors.json `_meta`, reach-scoping section 2 and here. The "found / est" table above is the all-hostile designer figure (`normal_hostile_designer`).
- Kill-cap basis: cells whose characters are ALL `null_cov_*`/`null_human_*` placeholders (crew-less Phantoms, Banshees, turrets, tuning forks) are flagged `crewless` and moved out of `normal_hostile` into `normal_hostile_vehicles_only` (squad class stays hostile; data kept). Rule evidence: the kill hook counts `actor_died` / `actor_delete(died=1)` (h3-kill-path.md section 4, Reach same chain, scoping 6.2), i.e. only things with an actor; whether a null-crew vehicle or turret has an actor that dies cannot be decided statically, so excluded (caps go down, never up), QUESTIONS #27. Normal `normal_hostile` / vehicles-only: m10 212/2, m20 211/15, m30 420/1, m35 269/21, m45 184/133 (42%), m50 269/28, m52 196/58, m60 451/37, m70 244/40, m70_bonus 189/16. `legendary_hostile_est` likewise excludes them.
- Minors: m1 = 28 k-assigned chapters, 27 chapter locations under #22 (A) (Lone Wolf `ct_hill` has k=1 but `pool: false`). m3 squads with an unresolvable character stay unknown and uncounted (m30 `sq_cov_ovr_banshees` 2, m45 `sq_cov_fin_hunters0` 2; <=0.6%), not guessed. m4 Character Type difficulty flags/chance are ignored (no conflicts found; noted in `RULE`). m5 `mule` (m30) and `reach_moa` (m10) squads are class other by the rule, although Mules do attack: a K decision. m2 feeds the 8.REACH.K "vehicle crew kill semantics" R item.
