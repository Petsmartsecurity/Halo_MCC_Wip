"""Build the Halo 3 kill-check catalog (8.H3.K, ADR-010) from data/halo3/actors.json.
Usage: python -I build_catalog.py <actors.json> <kill_catalog.json>   (reads + rewrites the catalog)
Milestone-only game: every H3 kill location is a formula of (mission_no, k) (ADR-001 Amendment A, ADR-009), so the catalog holds one
`kill_counts` entry per mission with hostile enemies (no id): the scan counts the apworld caps its milestones with.
  normal    = totals.normal_hostile          (sum of fire-team Normal counts of hostile-class squads)
  legendary = totals.legendary_hostile_est   (per fire team min(normal count, eligible locations), Legendary place-on)
Heroic takes the Normal figure (kills-all-games.md section 4 item 8). Squads / species / infection entries are not generated: species and
infection checks are OFF for H3 (section 4 item 3), and the DLL decides hostility itself (ADR-010).
Same contract as tools/h1/build_catalog.py for tools/shared/check_catalog.py: build(actors, old) and dumps(cat); kept entries are
never removed (a mission that vanishes from actors.json is marked retired)."""
import json, pathlib, sys

CAMPAIGN = ['005_intro', '010_jungle', '020_base', '030_outskirts', '040_voi', '050_floodvoi', '070_waste', '100_citadel', '110_hc',
            '120_halo', '130_epilogue']   # mission_no = index + 1 (MCC order, ADR-007)


def build(actors, old):
    cat = {k: dict(v) for k, v in old.items()}
    seen = set()
    for mission in CAMPAIGN:
        if mission not in actors:
            continue
        t = actors[mission]['totals']
        if t['normal_hostile'] <= 0 and t['legendary_hostile_est'] <= 0:
            continue   # Arrival / Epilogue: no hostile AI
        key = f'{mission}/counts'
        seen.add(key)
        cat[key] = {'kind': 'kill_counts', 'mission': mission, 'mission_no': CAMPAIGN.index(mission) + 1,
                    'normal': t['normal_hostile'], 'legendary': t['legendary_hostile_est']}
    for key in cat:
        if key not in seen and cat[key]['mission'] in actors:
            cat[key]['retired'] = True
    return cat


def dumps(cat):
    return json.dumps(dict(sorted(cat.items(), key=lambda kv: (CAMPAIGN.index(kv[1]['mission']), kv[0]))), indent=1) + '\n'


if __name__ == '__main__':
    actors = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'))
    out = pathlib.Path(sys.argv[2])
    old = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    out.write_bytes(dumps(build(actors, old)).encode('utf-8'))
    print(f'wrote {out}')
