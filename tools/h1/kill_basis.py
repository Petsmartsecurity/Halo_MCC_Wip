"""Measured kill basis per CE mission (PLAN 6.R): what one run of a mission really produces on Normal.
Usage: python -I kill_basis.py <telemetry_dir> <variant_teams.json> <out kill_basis.json> [--check]
--check exits 1 if the committed output differs from what the telemetry would give (gate).

A RUN is one mission_load (key: telemetry file + gen). The union of kills across runs is WRONG (b40 spans two sessions;
its union was 663 against a real complete run of 384), so every figure here is per run:
  counted - distinct actor handles whose death/erase the launcher would count (hostile countable variant, not a scripted
            unit_kill: ADR-003 amendment 2; same rule as reachability.py / KillTracker)
  swarm   - distinct Flood infection-form unit handles that died (PLAN 5.7 `swarm` lines, scripted unit_kill excluded)
  complete - the run has a mission_end with reason "won"
Basis = the largest figure over COMPLETE runs of that mission, so an abandoned or restarted partial run can never
lower it below a finished run. A mission with no complete run has basis 0 (no checks may be built on it). Difficulty
(PLAN 5.5): runs are grouped by the `difficulty` field of their mission_load line (difficulty.py); a log without the
field is Normal (the user played Normal), so `basis`/`swarm_basis` are the Normal group and every committed number stays.
A mission with complete runs on another difficulty also gets `by_difficulty: {name: {basis, swarm_basis}}`, and each run
that logged a difficulty carries it as `difficulty`.
Swarm basis 0 = no swarm data (the Flood missions logged before PLAN 5.7 exist, e.g. c10): no infection checks there."""
import json, pathlib, sys
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from build_catalog import hostile_variants, CAMPAIGN
from difficulty import DEFAULT, run_difficulty


def _ekf(e):
    v = e.get('ekf', 0)
    try:
        return int(v, 16) if isinstance(v, str) else int(v or 0)
    except ValueError:
        return 0xFF


def load_events(tele_dir):
    for p in sorted(pathlib.Path(tele_dir).glob('*.jsonl')):
        for line in p.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(e, dict):
                e['_file'] = p.name
                yield e


def runs(events, hostile):
    """-> {(file, gen): {'mission', 'counted', 'swarm', 'complete'}} for every mission_load run.
    hostile: {mission: set of hostile countable variant tag indices}."""
    out = {}
    counted, swarm = defaultdict(set), defaultdict(set)
    for e in events:
        key = (e['_file'], e.get('gen'))
        ev = e.get('ev')
        if ev == 'mission_load':
            out[key] = {'mission': e.get('mission'), 'complete': False, 'difficulty': run_difficulty(e),
                        'logged': e.get('difficulty') is not None}
        elif ev == 'mission_end' and key in out:
            if e.get('reason') == 'won':
                out[key]['complete'] = True
        elif ev in ('death', 'erase'):
            if key not in out or e.get('mission') != out[key]['mission']:
                continue
            if ev == 'death' and _ekf(e) != 0xFF and _ekf(e) & 0x20:
                continue  # scripted unit_kill: not a kill (QUESTIONS #5)
            if e.get('variant') in hostile.get(out[key]['mission'], ()) and e.get('ah') is not None:
                counted[key].add(e['ah'])
        elif ev == 'swarm':
            if key not in out or e.get('mission') != out[key]['mission'] or not e.get('unit'):
                continue
            if _ekf(e) & 0x20:
                continue
            swarm[key].add(e['unit'])
    for key, r in out.items():
        r['counted'] = len(counted[key])
        r['swarm'] = len(swarm[key])
    return out


def build(events, variant_teams):
    hostile = {m: set(hostile_variants(t)) for m, t in variant_teams.items()}
    per_run = runs(events, hostile)
    result = {}
    for m in CAMPAIGN:
        rs = sorted(((k, r) for k, r in per_run.items() if r['mission'] == m), key=lambda kr: kr[0])
        done = [r for _, r in rs if r['complete'] and r['difficulty'] == DEFAULT]
        result[m] = {
            'basis': max((r['counted'] for r in done), default=0),
            'swarm_basis': max((r['swarm'] for r in done), default=0),
            'runs': [dict({'file': k[0], 'gen': k[1], 'counted': r['counted'], 'swarm': r['swarm'], 'complete': r['complete']},
                          **({'difficulty': r['difficulty']} if r['logged'] else {}))
                     for k, r in rs],
        }
        other = {}
        for _, r in rs:
            if r['complete'] and r['difficulty'] != DEFAULT:
                o = other.setdefault(r['difficulty'], {'basis': 0, 'swarm_basis': 0})
                o['basis'] = max(o['basis'], r['counted'])
                o['swarm_basis'] = max(o['swarm_basis'], r['swarm'])
        if other:
            result[m]['by_difficulty'] = other
    return result


def render(result):
    return (json.dumps(result, indent=1, sort_keys=True) + '\n').encode('utf-8')


def main(argv):
    check = '--check' in argv
    args = [a for a in argv if a != '--check']
    if len(args) != 3:
        raise SystemExit(__doc__)
    tele, teams_path, out_path = args[0], pathlib.Path(args[1]), pathlib.Path(args[2])
    teams = json.loads(teams_path.read_text(encoding='utf-8'))
    text = render(build(list(load_events(tele)), teams))
    if check:
        if not out_path.exists() or out_path.read_bytes() != text:
            print(f'DRIFT: {out_path} is stale; run kill_basis.py without --check')
            return 1
        print(f'ok: {out_path.name} up to date')
        return 0
    out_path.write_bytes(text)
    print(f'wrote {out_path}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
