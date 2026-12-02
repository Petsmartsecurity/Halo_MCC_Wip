"""Fold a Halo 3 observe-only telemetry session (haloap_telemetry_*.jsonl) into a short report. Read-only.
Usage: python -I summarize_telemetry.py <telemetry.jsonl> [more.jsonl ...] [--json]
Reads only {"ev":"h3","msg":"ev=<name> n=<seq> tid=.. k=v ..."} lines (docs/telemetry-format.md, DLL hooks/h3_observe.cpp); every
other line is ignored, so friends' files can be folded together (give every file). Sections: hook install state, one block per mission
(map id -> code via data/halo3/missions.json): loads / resets / checkpoint continues, difficulty, reverts, restarts, quit signals,
game_won, chapter titles, kills / script kills / erases per character, lock decisions (8.H3.B2: `lock=<act> why=<why>` on change lines, quit
injections, suppressed events `sup=1`, `sent=` on a win), and a list of anomalies to look at (difficulty or scenario id disagreeing with the
options, actor salt mismatch = wrong actor stride, unknown death kind, hooks that did not install, a completion that was not sent, an attach
after a mission already loaded, drops). Counting rules (QA 8.H3.2 m2/m3): a checkpoint continue is booked as a continue only (its start line is
not a second load); erase totals are the per-start maximum of the line's running `cnt=`, not the number of lines (the DLL logs the first 400
of a start, then every 50th); shell message lines are lines, with their `rep=` counts summed apart."""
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
            'erases': collections.Counter(), 'erase_total': 0, 'unknown_deaths': 0, 'locks': collections.Counter(),
            'quit_injections': 0, 'suppressed_events': 0, 'completions_sent': 0})

    cur = {}  # per input file: the mission block code the next events belong to
    pending_ckpt = {}  # per input file: a `change src=checkpoint` whose `start kind=load` has not come yet (QA 8.H3.2 m2)
    erase_max = {}     # per input file: the largest running erase count since the current start (QA 8.H3.2 m3)

    def flush_erases(f):
        if erase_max.get(f) and cur.get(f):
            block(cur[f])['erase_total'] += erase_max[f]
        erase_max[f] = 0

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
        if ev == 'install' and e.get('late') == '1':
            flag(f'attached after a mission was already loaded (late=1 map={e.get("map")} lock={e.get("lock")}): that load had no lock decision')
        if ev == 'start':
            map_id = _int(e.get('map'))
            m = by_map.get(map_id)
            code = m['code'] if m else f'map_{map_id}'
            flush_erases(f)
            cur[f] = code
            b = block(code)
            if e.get('sup') == '1':
                b['suppressed_events'] += 1
            if e.get('ok') == '0':
                flag(f'{code}: main_game_start returned false')
            if e.get('kind') == 'load' and pending_ckpt.pop(f, False):
                pass  # the start of a checkpoint continue: already booked as a continue, not a second load
            elif e.get('kind') == 'load':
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
        if ev == 'change' and e.get('src') == 'checkpoint' and e.get('mode') == '1':
            pending_ckpt[f] = True
            cm = by_map.get(_int(e.get('map')))
            cc = cm['code'] if cm else code
            if cc:
                block(cc)['checkpoint_continues'] += 1
        elif ev == 'change' and e.get('src') == 'checkpoint' and code:
            block(code)['checkpoint_continues'] += 1
        if ev == 'change' and e.get('mode') in ('1', None) and e.get('lock'):
            cm = by_map.get(_int(e.get('map')))
            block(cm['code'] if cm else (code or 'unknown_mission'))['locks'][f"{e.get('lock')}:{e.get('why')}"] += 1
        if ev == 'lock_quit' and code:
            block(code)['quit_injections'] += 1
            if e.get('ok') == '0':
                flag(f'{code}: the quit sequence faulted (ok=0, via {e.get("via")})')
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
                if e.get('sent') == '1':
                    b['completions_sent'] += 1
                elif e.get('sent') == '0' and e.get('sup') != '1':
                    flag(f'{code}: a win in a pool mission was not sent (the load was not seen, or the seed was not reported)')
            else:
                b['won_repeats'] += 1
            if e.get('mode') not in ('1', None):
                flag(f'{code}: game_won with game mode {e.get("mode")}')
        elif ev == 'title':
            idx = _int(e.get('idx'))
            block(code)['titles'].append({'idx': idx, 'text': titles.get(code, {}).get(idx), 'dur': e.get('dur')})
            if e.get('sup') == '1':
                block(code)['suppressed_events'] += 1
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
                erase_max[f] = max(erase_max.get(f, 0), _int(e.get('cnt')) or 0)
            elif e.get('kind') == 'kill':
                b['kills'][label] += 1
            elif e.get('kind') == 'script':
                b['script_kills'][label] += 1
            else:
                b['unknown_deaths'] += 1
                flag(f'{code}: died with kind={e.get("kind")} (unit_die / ai_kill link not matched)')
            if c is None and tag is not None and ch:
                flag(f'{code}: character tag {tag} not in data/halo3/actors.json')
    for f in list(cur):
        flush_erases(f)
    for b in res['missions'].values():
        for k in ('kills', 'script_kills', 'erases', 'locks'):
            b[k] = dict(b[k].most_common())
    shell = collections.Counter(e.get('msg') for e in events if e.get('ev') == 'shell')
    res['shell'] = dict(sorted(shell.items(), key=lambda kv: (kv[0] is None, kv[0])))   # lines per message id
    reps = collections.Counter()
    for e in events:
        if e.get('ev') == 'shell' and _int(e.get('rep')):
            reps[e.get('msg')] += _int(e.get('rep'))
    res['shell_repeats'] = dict(reps)   # the coalesced repeats the lines stand for
    return res


def render(res):
    L = ['events: ' + ', '.join(f'{k}={v}' for k, v in sorted(res['events'].items()))]
    for i in res['installs']:
        L.append(f"install pass {i['pass']}: on={i['on']} off={i['off']}")
    for code, b in sorted(res['missions'].items()):
        L.append(f"{code}: loads={b['loads']} {b['difficulties']} resets={b['resets']} checkpoint_continues={b['checkpoint_continues']} "
                 f"reverts={b['reverts']} restarts={b['restarts']} quits={b['quits']} won={b['won']}(+{b['won_repeats']} repeats)")
        if b['locks'] or b['quit_injections'] or b['suppressed_events'] or b['completions_sent']:
            L.append(f"  lock decisions: {b['locks']} quit injections={b['quit_injections']} suppressed events={b['suppressed_events']} completions sent={b['completions_sent']}")
        if b['titles']:
            L.append('  titles: ' + ', '.join(f"{t['idx']}={t['text'] or '?'}" for t in b['titles']))
        for k in ('kills', 'script_kills', 'erases'):
            if b[k]:
                total = f", {b['erase_total']} in all by the running count" if k == 'erases' else ''
                L.append(f'  {k} (lines {sum(b[k].values())}{total}): ' + ', '.join(f'{n} x{c}' for n, c in b[k].items()))
        if b['unknown_deaths']:
            L.append(f"  unknown-kind deaths: {b['unknown_deaths']}")
    if res['shell']:
        L.append('shell message lines by id: ' + ', '.join(f'{k}x{v}' for k, v in res['shell'].items())
                 + ((' (+ coalesced repeats ' + ', '.join(f'{k}x{v}' for k, v in res['shell_repeats'].items()) + ')') if res['shell_repeats'] else ''))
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
