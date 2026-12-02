"""Fold a Halo 3: ODST observe-only telemetry session (haloap_telemetry_*.jsonl) into a short report. Read-only.
Usage: python -I summarize_telemetry.py <telemetry.jsonl> [more.jsonl ...] [--json]
Reads only {"ev":"odst","msg":"ev=<name> n=<seq> tid=.. k=v ..."} lines (docs/telemetry-format.md, DLL hooks/odst_observe.cpp); every other
line is ignored, so friends' files can be folded together (give every file). The line grammar and the integer/hex helpers are the Halo 3
summariser's (tools/h3/summarize_telemetry.py, loaded by path: ODST is the same engine family and the same `k=v` format).
Sections: hook install state, one block per map (options map id -> code via data/odst/missions.json): loads / resets / checkpoint continues,
difficulty, reverts, restarts, quit signals, `level_advance` calls (the mission completion, QA R1 M1: id, n, once, hub), `game_won` (expected only
in c200 and Firefight), titles, gp sets (script ids vs other-caller count), beacons, audio shorts, segments, gp store words at start, kills / script
kills / erases per character tag, Firefight lines (`surv=1`: never counted as campaign), and anomalies to look at (difficulty or scenario id
disagreeing with the options, actor salt mismatch = wrong stride, unknown death kind, hooks that did not install, a win or a second
level_advance in a campaign map, attach after a mission had loaded, drops). Counting rules as for Halo 3: a checkpoint continue is booked as a
continue only; erase totals are the per-start maximum of the line's running `cnt=`."""
import collections, importlib.util, json, pathlib, sys

ROOT = pathlib.Path(__file__).parents[2]
DATA = ROOT / 'data' / 'odst'
DIFFS = {0: 'easy', 1: 'normal', 2: 'heroic', 3: 'legendary'}
_spec = importlib.util.spec_from_file_location('h3_summarize_telemetry_base', ROOT / 'tools' / 'h3' / 'summarize_telemetry.py')
_h3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_h3)
parse_msg, _int = _h3.parse_msg, _h3._int
ANCHOR_FLAGS = ('tls', 'scn', 'load', 'reset', 'queue', 'ckpt', 'menu', 'kill', 'aikill', 'gpset')
FINAL_WIN_MAP = 'c200'   # the Epilogue's end_mission is the only campaign game_won (QA R1 M1)


def load_events(paths):
    for src, path in enumerate(paths):
        for line in pathlib.Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get('ev') == 'odst' and isinstance(row.get('msg'), str):
                ev = parse_msg(row['msg'])
                ev['t'], ev['file'] = row.get('t'), src
                yield ev


def _tables():
    missions = json.loads((DATA / 'missions.json').read_text(encoding='utf-8'))['missions']
    return {m['legacy_id']: m for m in missions}


def summarize(events, tables=None):
    by_map = tables or _tables()
    events = list(events)
    res = {'events': dict(collections.Counter(e.get('ev', '?') for e in events)), 'installs': [], 'missions': {}, 'anomalies': []}
    anomalies = res['anomalies']

    def flag(msg):
        if msg not in anomalies:
            anomalies.append(msg)

    def code_of(map_id):
        m = by_map.get(map_id)
        return m['code'] if m else (f'map_{map_id}' if map_id is not None else None)

    def block(code):
        return res['missions'].setdefault(code, {
            'loads': 0, 'resets': 0, 'checkpoint_continues': 0, 'difficulties': {}, 'reverts': 0, 'restarts': 0, 'quits': 0,
            'won': 0, 'won_repeats': 0, 'advances': [], 'completions': 0, 'hub_completions': 0, 'titles': [],
            'gp_script': [], 'gp_other': 0, 'beacons': [], 'audio': [], 'segments': [], 'gp_store': [], 'firefight_events': 0,
            'kills': collections.Counter(), 'script_kills': collections.Counter(), 'erases': collections.Counter(), 'erase_total': 0,
            'unknown_deaths': 0, 'firefight_starts': 0, 'firefight_kills': 0, 'firefight_erases': 0})

    cur, pending_ckpt, erase_max, in_ff = {}, {}, {}, {}   # in_ff: the current start of this file was Firefight (surv=1)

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
            for k in ANCHOR_FLAGS:
                if e.get(k) == '0':
                    flag(f'install: {k} link/anchor not resolved (pass {e.get("pass")})')
            if e.get('late') == '1':
                flag(f'attached after a mission was already loaded (late=1 map={e.get("map")})')
        if _int(e.get('drop')):
            flag(f'{e["drop"]} message(s) dropped before {ev} n={e.get("seq")} (pipe down)')
        if ev == 'start':
            map_id = _int(e.get('map'))
            code = code_of(map_id)
            flush_erases(f)
            cur[f] = code
            b = block(code)
            in_ff[f] = e.get('surv') == '1'
            if in_ff[f]:
                b['firefight_events'] += 1
                b['firefight_starts'] += 1
            if e.get('ok') == '0':
                flag(f'{code}: main_game_start returned false')
            if in_ff[f]:
                pass   # Firefight: booked under firefight_starts only, never as a campaign load / reset / difficulty
            elif e.get('kind') == 'load' and pending_ckpt.pop(f, False):
                pass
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
            if e.get('surv') not in (None, '-1') and e.get('osurv') not in (None, '-') and e.get('surv') != e.get('osurv'):
                flag(f'{code}: survival flag G[0x173]={e.get("surv")} != options+0x163={e.get("osurv")}')
            if map_id not in by_map:
                flag(f'unknown map id {map_id} (not in data/odst/missions.json)')
            continue
        code = cur.get(f)
        if ev == 'gpstore':
            if code:
                block(code)['gp_store'].append({'kind': e.get('kind'), 'nz': _int(e.get('nz')), 'w': e.get('w')})
            continue
        if ev == 'change' and e.get('src') == 'checkpoint' and e.get('mode') == '1':
            pending_ckpt[f] = True
            cc = code_of(_int(e.get('map'))) or code
            if cc:
                block(cc)['checkpoint_continues'] += 1
        if ev == 'change' and e.get('quit') == '1' and code:
            block(code)['quits'] += 1
        if ev in ('revert', 'restart', 'won', 'title', 'died', 'erase', 'gp', 'beacon', 'audio', 'segment', 'level_advance') and not code:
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
            if e.get('surv') == '1':
                b['firefight_events'] += 1
            elif e.get('surv') == '0' and code != FINAL_WIN_MAP:
                flag(f'{code}: game_won in a campaign map other than {FINAL_WIN_MAP} (expected: only the Epilogue and Firefight)')
        elif ev == 'level_advance':
            mcode = code_of(_int(e.get('map'))) or code
            b = block(mcode)
            adv = {'id': e.get('id'), 'n': _int(e.get('n')), 'once': e.get('once') == '1', 'hub': e.get('hub') == '1', 'surv': e.get('surv')}
            b['advances'].append(adv)
            if e.get('surv') == '1':
                b['firefight_events'] += 1
            if adv['once']:
                b['completions'] += 1
                if adv['hub']:
                    b['hub_completions'] += 1
            elif e.get('surv') == '0':
                flag(f'{mcode}: level_advance n={e.get("n")} (a second call in one load)')
            elif e.get('surv') in (None, '-1'):
                flag(f'{mcode}: level_advance with unreadable surv')
        elif ev == 'title':
            block(code)['titles'].append({'idx': _int(e.get('idx')), 'dur': e.get('dur')})
        elif ev == 'gp':
            b = block(code)
            if e.get('src') == 'script':
                b['gp_script'].append(e.get('id'))
            else:
                b['gp_other'] += 1
        elif ev == 'beacon':
            block(code)['beacons'].append(e.get('id'))
            if e.get('known') == '0':
                flag(f'{code}: beacon id {e.get("id")} outside 0x4ed..0x4f2')
        elif ev == 'audio':
            block(code)['audio'].append(_int(e.get('raw')))
        elif ev == 'segment':
            block(code)['segments'].append(e.get('name'))
        elif ev in ('died', 'erase'):
            b = block(code)
            ch = _int(e.get('ch'), 16)
            label = f'tag {ch & 0xFFFF}' if ch is not None else 'actor unreadable'
            if e.get('salt') == 'bad':
                flag(f'{code}: actor salt mismatch on {ev} (stride/array layout wrong?)')
            if in_ff.get(f):   # Firefight deaths are not campaign kills
                b['firefight_kills' if ev == 'died' else 'firefight_erases'] += 1
                continue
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
    for f in list(cur):
        flush_erases(f)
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
                 f"reverts={b['reverts']} restarts={b['restarts']} quits={b['quits']} won={b['won']}(+{b['won_repeats']} repeats) "
                 f"completions={b['completions']} hub_completions={b['hub_completions']}")
        if b['advances']:
            L.append('  level_advance: ' + ', '.join(f"id={a['id']} n={a['n']} once={int(a['once'])} surv={a['surv']}" for a in b['advances']))
        if b['firefight_events']:
            L.append(f"  firefight (surv=1): lines {b['firefight_events']}, starts {b['firefight_starts']}, deaths {b['firefight_kills']}, erases {b['firefight_erases']} (not counted above)")
        if b['titles']:
            L.append('  titles: ' + ', '.join(str(t['idx']) for t in b['titles']))
        if b['gp_script'] or b['gp_other']:
            L.append(f"  gp script sets: {', '.join(b['gp_script']) or '-'}; other-caller lines: {b['gp_other']}")
        if b['gp_store']:
            L.append('  gp store at start: ' + '; '.join(f"{g['kind']} nz={g['nz']} {g['w']}" for g in b['gp_store']))
        for k in ('beacons', 'audio', 'segments'):
            if b[k]:
                L.append(f'  {k}: ' + ', '.join(str(x) for x in b[k]))
        for k in ('kills', 'script_kills', 'erases'):
            if b[k]:
                total = f", {b['erase_total']} in all by the running count" if k == 'erases' else ''
                L.append(f'  {k} (lines {sum(b[k].values())}{total}): ' + ', '.join(f'{n} x{c}' for n, c in b[k].items()))
        if b['unknown_deaths']:
            L.append(f"  unknown-kind deaths: {b['unknown_deaths']}")
    if res['shell']:
        L.append('shell message lines by id: ' + ', '.join(f'{k}x{v}' for k, v in res['shell'].items()))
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
