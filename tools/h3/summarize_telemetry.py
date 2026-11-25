"""Fold a Halo 3 observe-only telemetry session (haloap_telemetry_*.jsonl) into a short report. Read-only.
Usage: python -I summarize_telemetry.py <telemetry.jsonl> [more.jsonl ...] [--json]
Reads only {"ev":"h3","msg":"ev=<name> n=<seq> tid=.. k=v ..."} lines (docs/telemetry-format.md, DLL hooks/h3_observe.cpp); every
other line is ignored, so friends' files can be folded together (give every file). Sections: hook install state, one block per mission
(map id -> code via data/halo3/missions.json): loads / resets / checkpoint continues, difficulty, reverts, restarts, quit signals,
game_won, chapter titles, kills / script kills / erases per character, and a list of anomalies to look at (difficulty or scenario id
disagreeing with the options, actor salt mismatch = wrong actor stride, unknown death kind, hooks that did not install, drops)."""
import collections, json, pathlib, sys

DATA = pathlib.Path(__file__).parents[2] / 'data' / 'halo3'
DIFFS = {0: 'easy', 1: 'normal', 2: 'heroic', 3: 'legendary'}


def parse_msg(msg):
    """'ev=died n=3 tid=1 kind=kill' -> dict (a later repeat of a key wins). The first n= is the sequence number ('seq')."""
    out, seq = {}, False
    for tok in msg.split():
        if '=' not in tok:
            continue
        k, v = tok.split('=', 1)
        if k == 'n' and not seq:
            k, seq = 'seq', True
        out[k] = v
    return out


def _int(v, base=10):
    try:
        return int(v, base)
    except (TypeError, ValueError):
        return None


def load_events(paths):
    for src, path in enumerate(paths):
        for line in pathlib.Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get('ev') == 'h3' and isinstance(row.get('msg'), str):
                ev = parse_msg(row['msg'])
                ev['t'], ev['file'] = row.get('t'), src
                yield ev


def _tables():
    missions = json.loads((DATA / 'missions.json').read_text(encoding='utf-8'))['missions']
    actors = json.loads((DATA / 'actors.json').read_text(encoding='utf-8'))
    by_map = {m['legacy_map_id']: m for m in missions}
    titles = {m['code']: {c['title_index']: c['text'] for c in m['chapters'] if c.get('used')} for m in missions}
    chars = {code: {c['tag_index']: c for c in a['characters']} for code, a in actors.items() if 'characters' in a}
    return by_map, titles, chars


def summarize(events, tables=None):
    by_map, titles, chars = tables or _tables()
    events = list(events)
    res = {'events': dict(collections.Counter(e.get('ev', '?') for e in events)), 'installs': [], 'missions': {}, 'anomalies': []}
    anomalies = res['anomalies']

    def flag(msg):
        if msg not in anomalies:
            anomalies.append(msg)

    def block(code):
        return res['missions'].setdefault(code, {
            'loads': 0, 'resets': 0, 'checkpoint_continues': 0, 'difficulties': {}, 'reverts': 0, 'restarts': 0, 'quits': 0,
            'won': 0, 'won_repeats': 0, 'titles': [], 'kills': collections.Counter(), 'script_kills': collections.Counter(),
            'erases': collections.Counter(), 'unknown_deaths': 0})

    cur = {}  # per input file: the mission block code the next events belong to
    for e in events:
        ev, f = e.get('ev'), e['file']
        if ev == 'install':
            res['installs'].append({'pass': _int(e.get('pass')), 'on': e.get('on'), 'off': e.get('off')})
            if e.get('off') not in (None, '-'):
                flag('hooks not installed: ' + e['off'])
            for k in ('tls', 'scn', 'load', 'reset', 'queue', 'ckpt', 'menu', 'kill', 'aikill'):
                if e.get(k) == '0':
                    flag(f'install: {k} link/anchor not resolved (pass {e.get("pass")})')
        if _int(e.get('drop')):
            flag(f'{e["drop"]} message(s) dropped before {ev} n={e.get("seq")} (pipe down)')
        if ev == 'start':
            map_id = _int(e.get('map'))
            m = by_map.get(map_id)
            code = m['code'] if m else f'map_{map_id}'
            cur[f] = code
            b = block(code)
            if e.get('ok') == '0':
                flag(f'{code}: main_game_start returned false')
            if e.get('kind') == 'load':
                b['loads'] += 1
                name = DIFFS.get(_int(e.get('diff')), e.get('diff'))
                b['difficulties'][name] = b['difficulties'].get(name, 0) + 1
            elif e.get('kind') == 'reset':
                b['resets'] += 1
            else:
                flag(f'{code}: start with kind={e.get("kind")} (return address not classified)')
            if e.get('diff') not in (None, '-') and e.get('gdiff') not in (None, '-1') and e.get('diff') != e.get('gdiff'):
                flag(f'{code}: options difficulty {e.get("diff")} != game globals {e.get("gdiff")} after start')
            scn = e.get('scn', '-')
            if scn != '-' and scn != f'{e.get("camp")}/{e.get("map")}':
                flag(f'{code}: scenario tag {scn} != options {e.get("camp")}/{e.get("map")}')
            if m is None:
                flag(f'unknown map id {map_id} (not in data/halo3/missions.json)')
            continue
        code = cur.get(f)
        if ev == 'change' and e.get('src') == 'checkpoint' and code:
            block(code)['checkpoint_continues'] += 1
        if ev == 'change' and e.get('quit') == '1':
            if code:
                block(code)['quits'] += 1
        if ev in ('revert', 'restart', 'won', 'title', 'died', 'erase') and not code:
            flag(f'{ev} before any start line (hooks attached mid-mission or file cut)')
            code = cur[f] = 'unknown_mission'
        if ev == 'revert':
            block(code)['reverts'] += 1
        elif ev == 'restart':
            block(code)['restarts'] += 1
        elif ev == 'won':
            b = block(code)
            if e.get('first') == '1':
                b['won'] += 1
            else:
                b['won_repeats'] += 1
            if e.get('mode') not in ('1', None):
                flag(f'{code}: game_won with game mode {e.get("mode")}')
        elif ev == 'title':
            idx = _int(e.get('idx'))
            block(code)['titles'].append({'idx': idx, 'text': titles.get(code, {}).get(idx), 'dur': e.get('dur')})
        elif ev in ('died', 'erase'):
            b = block(code)
            ch = _int(e.get('ch'), 16)
            tag = ch & 0xFFFF if ch is not None else None
            c = chars.get(code, {}).get(tag)
            label = f'{c["name"].rsplit(chr(92), 1)[-1]} [{c["team"]}]' if c else (f'tag {tag}' if tag is not None else 'actor unreadable')
            if e.get('salt') == 'bad':
                flag(f'{code}: actor salt mismatch on {ev} (stride/array layout wrong?)')
            if ev == 'erase':
                b['erases'][label] += 1
            elif e.get('kind') == 'kill':
                b['kills'][label] += 1
            elif e.get('kind') == 'script':
                b['script_kills'][label] += 1
            else:
                b['unknown_deaths'] += 1
                flag(f'{code}: died with kind={e.get("kind")} (unit_die / ai_kill link not matched)')
            if c is None and tag is not None and ch:
                flag(f'{code}: character tag {tag} not in data/halo3/actors.json')
    for b in res['missions'].values():
        for k in ('kills', 'script_kills', 'erases'):
            b[k] = dict(b[k].most_common())
    shell = collections.Counter(e.get('msg') for e in events if e.get('ev') == 'shell')
    res['shell'] = dict(sorted(shell.items(), key=lambda kv: (kv[0] is None, kv[0])))
    return res


def render(res):
    L = ['events: ' + ', '.join(f'{k}={v}' for k, v in sorted(res['events'].items()))]
    for i in res['installs']:
        L.append(f"install pass {i['pass']}: on={i['on']} off={i['off']}")
    for code, b in sorted(res['missions'].items()):
        L.append(f"{code}: loads={b['loads']} {b['difficulties']} resets={b['resets']} checkpoint_continues={b['checkpoint_continues']} "
                 f"reverts={b['reverts']} restarts={b['restarts']} quits={b['quits']} won={b['won']}(+{b['won_repeats']} repeats)")
        if b['titles']:
            L.append('  titles: ' + ', '.join(f"{t['idx']}={t['text'] or '?'}" for t in b['titles']))
        for k in ('kills', 'script_kills', 'erases'):
            if b[k]:
                L.append(f'  {k} ({sum(b[k].values())}): ' + ', '.join(f'{n} x{c}' for n, c in b[k].items()))
        if b['unknown_deaths']:
            L.append(f"  unknown-kind deaths: {b['unknown_deaths']}")
    if res['shell']:
        L.append('shell message ids: ' + ', '.join(f'{k}x{v}' for k, v in res['shell'].items()))
    L.append('anomalies: ' + ('none' if not res['anomalies'] else ''))
    L.extend('  - ' + a for a in res['anomalies'])
    return '\n'.join(L)


def main(argv):
    as_json = '--json' in argv
    paths = [a for a in argv if a != '--json']
    if not paths:
        raise SystemExit(__doc__)
    res = summarize(load_events(paths))
    print(json.dumps(res, indent=1) if as_json else render(res))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
