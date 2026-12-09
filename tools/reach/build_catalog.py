"""Build the Halo: Reach kill-check catalog (8.REACH.K, ADR-010 Reach amendment) from data/reach/actors.json.
Usage: python -I build_catalog.py <actors.json> <kill_catalog.json>   (reads + rewrites the catalog)
Milestone-only game, same shape as tools/h3/build_catalog.py: one `kill_counts` entry per pool mission with hostile AI (no id; every Reach kill
location is a formula of (mission_no, k), ADR-009), holding the scan counts the apworld caps its milestones with:
  normal    = totals.normal_hostile          (designer cells of hostile squads active on Normal, crew-less vehicle / turret / null_cov
                                              placeholder cells EXCLUDED: QUESTIONS #27; templated cells duplicate designer cells and are never added)
  legendary = totals.legendary_hostile_est   (same rule with the Legendary difficulty flags)
Heroic takes the Normal figure (kills-all-games.md section 4 item 8). mission_no = the MCC order of data/reach/missions.json (1..12).
Missions with no kill checks: Noble Actual / Credits (no AI), Lone Wolf m70_bonus (always open, no checks: it has hostile AI but is not a pool mission).
Same contract as tools/h1/build_catalog.py for tools/shared/check_catalog.py: build(actors, old) and dumps(cat); kept entries are never removed
(a mission that vanishes from actors.json is marked retired)."""
import json, pathlib, sys

# (code, mission_no): the nine pool missions in MCC order (data/reach/missions.json `n`); Lone Wolf (m70_bonus) is deliberately absent
MISSIONS = [('m10', 2), ('m20', 3), ('m30', 4), ('m35', 5), ('m45', 6), ('m50', 7), ('m52', 8), ('m60', 9), ('m70', 10)]
ORDER = [c for c, _ in MISSIONS] + ['m70_bonus']


def build(actors, old):
    cat = {k: dict(v) for k, v in old.items()}
    seen = set()
    for code, no in MISSIONS:
        if code not in actors:
            continue
        t = actors[code]['totals']
        if t['normal_hostile'] <= 0 and t['legendary_hostile_est'] <= 0:
            continue
        key = f'{code}/counts'
        seen.add(key)
        cat[key] = {'kind': 'kill_counts', 'mission': code, 'mission_no': no, 'normal': t['normal_hostile'], 'legendary': t['legendary_hostile_est']}
    for key in cat:
        if key not in seen and cat[key]['mission'] in actors:
            cat[key]['retired'] = True
    return cat


def dumps(cat):
    return json.dumps(dict(sorted(cat.items(), key=lambda kv: (ORDER.index(kv[1]['mission']) if kv[1]['mission'] in ORDER else 99, kv[0]))), indent=1) + '\n'


if __name__ == '__main__':
    actors = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'))
    out = pathlib.Path(sys.argv[2])
    old = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    out.write_bytes(dumps(build(actors, old)).encode('utf-8'))
    print(f'wrote {out}')
