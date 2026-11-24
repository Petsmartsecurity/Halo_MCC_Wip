"""Fold a Halo 2 observe-only telemetry session (haloap_telemetry_*.jsonl) into a short report. Read-only.
Usage: python -I summarize_telemetry.py <telemetry.jsonl> [skulls.json] [--json]
Reads only {"ev":"h2","msg":"ev=<name> n=<seq> tid=.. k=v ..."} lines (docs/telemetry-format.md); every other line is ignored.
Sections: event counts; skulls (PLAN 8.H2.9b): per skull id which paths fired (claim = skull_claim 0x6ef410, notify_script =
claim_notify called from it, notify_event = claim_notify called from the IWHBYD event handler 0x73dd30), mission code, difficulty,
and every skull_apply_opts line (MCC mask, active skulls before/after, decoded to names) so the open runtime questions
R1 / R2 / R3 and QA 8.H2.9 M1 / M2 can be answered from one session."""
import collections, json, pathlib, sys

DEFAULT_SKULLS = pathlib.Path(__file__).parents[2] / 'data' / 'halo2' / 'skulls.json'


def parse_msg(msg):
    """'ev=skull n=3 tid=1 path=claim n=5' -> dict; a repeated key keeps the LAST value under key and every value under key+'*'.
    The leading n= is the sequence number (kept as 'seq'), a later n= is the skull id."""
    out, seq_seen = {}, False
    for tok in msg.split():
        if '=' not in tok:
            continue
        k, v = tok.split('=', 1)
        if k == 'n' and not seq_seen:
            k, seq_seen = 'seq', True
        out[k] = v
    return out


def _int(v, base=10):
    try:
        return int(v, base)
    except (TypeError, ValueError):
        return None


def load_events(path):
    for line in pathlib.Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get('ev') == 'h2' and isinstance(row.get('msg'), str):
            ev = parse_msg(row['msg'])
            ev['t'] = row.get('t')
            yield ev


def _bits(mask):
    return [i for i in range(64) if mask >> i & 1]


def summarize(events, skulls):
    events = list(events)
    hidden = {h['n']: h for h in skulls['hidden']}
    cat = {c['n']: c for c in skulls['catalog']}
    bit_to_n = {c['bit']: c['n'] for c in skulls['catalog']}
    res = {'events': dict(collections.Counter(e.get('ev', '?') for e in events))}

    claims = collections.defaultdict(lambda: collections.defaultdict(list))
    for e in events:
        if e.get('ev') != 'skull':
            continue
        n = _int(e.get('n'))
        claims[n][e.get('path', '?')].append({'code': e.get('code'), 'tick': e.get('tick'), 'diff': _int(e.get('diff')), 'src': e.get('src')})
    rows = []
    for n in sorted(claims, key=lambda k: (k is None, k)):
        paths = claims[n]
        h = hidden.get(n)
        first = next(iter(next(iter(paths.values()))), {})
        row = {'n': n, 'name': cat[n]['name'] if n in cat else None, 'paths': {p: len(v) for p, v in sorted(paths.items())},
               'code': first.get('code'), 'diff': first.get('diff'), 'notes': []}
        if h is None:
            row['notes'].append('not a hidden skull id')
        else:
            row['expected_code'] = h['code']
            row['legendary_only'] = h['legendary_only']
            if any(c.get('code') not in (h['code'], None, '-', '?') for v in paths.values() for c in v):
                row['notes'].append(f'seen in a different mission than {h["code"]}')
            if h['legendary_only'] and row['diff'] not in (None, -1, 3):
                row['notes'].append('Legendary-only skull claimed on a lower difficulty')
        if 'claim' in paths and n != 5 and 'notify_script' not in paths:
            row['notes'].append('claim without its host notify (script path)')
        if n == 5:
            row['notes'].append('IWHBYD: ' + ', '.join(f'{p} x{c}' for p, c in sorted(row['paths'].items())))
        rows.append(row)
    res['skull_claims'] = rows

    applies = []
    for e in events:
        if e.get('ev') != 'skull_apply':
            continue
        mask, pre, act = (_int(e.get(k), 16) if e.get(k) not in (None, '-') else None for k in ('mask', 'pre', 'act'))
        row = {'code': e.get('code'), 'tick': e.get('tick'), 'mode': _int(e.get('mode')), 'diff': _int(e.get('diff')),
               'mask_bits': _bits(mask) if mask is not None else None,
               'pre': [cat[i]['name'] for i in _bits(pre) if i in cat] if pre is not None else None,
               'act': [cat[i]['name'] for i in _bits(act) if i in cat] if act is not None else None, 'notes': []}
        if mask is not None:
            want = {bit_to_n[b] for b in _bits(mask) if b in bit_to_n}
            if mask and not want:
                row['notes'].append('mask has no Halo 2 skull bit')
            if act is not None:
                missing = sorted(want - set(_bits(act)))
                extra = sorted(set(_bits(act)) - want - set(_bits(pre or 0)))
                if missing:
                    row['notes'].append('mask bits not active after apply: ' + ', '.join(cat[i]['name'] for i in missing))
                if extra:
                    row['notes'].append('active after apply but not in mask: ' + ', '.join(cat[i]['name'] for i in extra))
        if pre:
            row['notes'].append('stale state: skulls already active before this apply (QA M2)')
        applies.append(row)
    res['skull_applies'] = applies
    res['stale_state_seen'] = any(a['pre'] for a in applies)
    res['mask_seen'] = any(a['mask_bits'] for a in applies)
    return res


def render(res):
    L = ['events: ' + ', '.join(f'{k}={v}' for k, v in sorted(res['events'].items()))]
    L.append(f"skull claims ({len(res['skull_claims'])} skull ids seen):")
    for r in res['skull_claims']:
        paths = ', '.join(f'{p} x{c}' for p, c in r['paths'].items())
        L.append(f"  n={r['n']} {r['name']}: {paths}; code={r['code']} diff={r['diff']}" + ('; ' + '; '.join(r['notes']) if r['notes'] else ''))
    if not res['skull_claims']:
        L.append('  none (no skull picked up, or the skull hooks are off: check the install line for skull_claim)')
    L.append(f"skull_apply lines: {len(res['skull_applies'])}  (mask seen: {res['mask_seen']}, stale state seen: {res['stale_state_seen']})")
    for a in res['skull_applies']:
        L.append(f"  code={a['code']} tick={a['tick']} mode={a['mode']} diff={a['diff']} mask_bits={a['mask_bits']} pre={a['pre']} act={a['act']}"
                 + ('; ' + '; '.join(a['notes']) if a['notes'] else ''))
    return '\n'.join(L)


def main(argv):
    as_json = '--json' in argv
    args = [a for a in argv if a != '--json']
    if not args or len(args) > 2:
        raise SystemExit(__doc__)
    skulls = json.loads(pathlib.Path(args[1] if len(args) == 2 else DEFAULT_SKULLS).read_text(encoding='utf-8'))
    res = summarize(load_events(args[0]), skulls)
    print(json.dumps(res, indent=1) if as_json else render(res))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
