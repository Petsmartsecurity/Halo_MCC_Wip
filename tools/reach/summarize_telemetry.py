"""Fold a Halo: Reach observe-only telemetry session (haloap_telemetry_*.jsonl) into a short report. Read-only.
Usage: python -I summarize_telemetry.py <telemetry.jsonl> [more.jsonl ...] [--json]
Reads only {"ev":"reach","msg":"ev=<name> n=<seq> tid=.. k=v ..."} lines (docs/telemetry-format.md, DLL hooks/reach_observe.cpp); every other
line is ignored, so friends' files can be folded together (give every file). The line grammar and the integer helpers are the Halo 3
summariser's (tools/h3/summarize_telemetry.py, loaded by path: same `k=v` format).
Sections: hook install state, one block per campaign map (options map id -> code via data/reach/missions.json `legacy_map_id`): loads / resets /
checkpoint continues, difficulty fields (diffO / diffG, raw: the order is R), reverts, restarts, quits, `won` lines with their source (only
`src=script` with `counts=1` is a mission completion; `forced` = the game-end handler, win time 0: only in sessions recorded before 2026-12-06, the hook now sits on the script evaluate), chapter titles (every call, and the
chapters the dedupe `changed to a non-zero id, once per (load, map, sid)` marked due), segments, kills / script kills / erases per raw actor
tag, and anomalies to look at. Firefight (any map id outside the 12 campaign ids, or a game type other than 3) is kept in its own block and is
never counted as a campaign load, completion or kill. Counting rules as for Halo 3: a checkpoint continue is booked as a continue only; erase
totals are the per-start maximum of the line's running `cnt=`."""
import collections, importlib.util, json, pathlib, sys

ROOT = pathlib.Path(__file__).parents[2]
DATA = ROOT / 'data' / 'reach'
_spec = importlib.util.spec_from_file_location('h3_summarize_telemetry_base', ROOT / 'tools' / 'h3' / 'summarize_telemetry.py')
_h3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_h3)
parse_msg, _int = _h3.parse_msg, _h3._int
ANCHOR_FLAGS = ('tls', 'scn', 'load', 'reset', 'queue', 'ckpt', 'menu', 'kill', 'aikill', 'wonscript')
FIREFIGHT = 'firefight'   # the block of every non-campaign run
CAMPAIGN_GTYPE = '3'


def _hex(v):
    """A hex u64 field of the skull lines ("-" or missing = unreadable) -> int or None."""
    try:
        return int(v, 16) if v not in (None, '-') else None
    except ValueError:
        return None


def load_events(paths):
    for src, path in enumerate(paths):
        for line in pathlib.Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get('ev') == 'reach' and isinstance(row.get('msg'), str):
                ev = parse_msg(row['msg'])
                ev['t'], ev['file'] = row.get('t'), src
                yield ev


def _tables():
    missions = json.loads((DATA / 'missions.json').read_text(encoding='utf-8'))['missions']
    return {m['legacy_map_id']: m for m in missions}


def _actor_label(e):
    raw = (e.get('raw') or '').split(',')
    return 'raw ' + ','.join(raw[:2]) if raw and raw[0] else 'actor unreadable'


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
            'loads': 0, 'resets': 0, 'checkpoint_continues': 0, 'diffs': {}, 'gtypes': {}, 'reverts': 0, 'restarts': 0, 'quits': 0,
            'wons': [], 'completions': 0, 'forced_ends': 0, 'title_calls': 0, 'chapters': [], 'segments': [],
            'kills': collections.Counter(), 'script_kills': collections.Counter(), 'erases': collections.Counter(), 'erase_total': 0,
            'unknown_deaths': 0, 'starts': 0, 'firefight_lines': 0})

    cur, pending_ckpt, erase_max, in_ff = {}, {}, {}, {}   # in_ff: the current start of this file was not a campaign run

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
            gtype = e.get('gtype')
            if map_id is None:
                flag(f'start with unreadable options (map={e.get("map")}): not booked as a campaign load')
            ff = map_id not in by_map or (gtype not in (None, '-1') and gtype != CAMPAIGN_GTYPE)
            flush_erases(f)
            in_ff[f] = ff
            code = cur[f] = FIREFIGHT if ff else code_of(map_id)
            b = block(code)
            b['starts'] += 1
            if ff:
                pending_ckpt.pop(f, False)   # a continue request before a Firefight start must not turn the next campaign load into a continue
                b['firefight_lines'] += 1
                b.setdefault('firefight_maps', {})
                b['firefight_maps'][str(map_id)] = b['firefight_maps'].get(str(map_id), 0) + 1
                gt = f'gtype={gtype} mode={e.get("mode")} g11={e.get("g11")}'
                b['gtypes'][gt] = b['gtypes'].get(gt, 0) + 1
                continue
            if e.get('ok') == '0':
                flag(f'{code}: game_start returned false')
            if e.get('kind') == 'load' and pending_ckpt.pop(f, False):
                pass
            elif e.get('kind') == 'load':
                b['loads'] += 1
                key = f'diffO={e.get("diffO")} diffG={e.get("diffG")}'
                b['diffs'][key] = b['diffs'].get(key, 0) + 1
            elif e.get('kind') == 'reset':
                b['resets'] += 1
            else:
                flag(f'{code}: start with kind={e.get("kind")} (return address not classified)')
            gt = f'gtype={gtype} mode={e.get("mode")}'
            b['gtypes'][gt] = b['gtypes'].get(gt, 0) + 1
            if gtype not in (None, '-1', CAMPAIGN_GTYPE) or e.get('mode') not in (None, '1'):
                flag(f'{code}: campaign map with {gt} (the gate expects gtype=3 mode=1)')
            if e.get('diffO') not in (None, '-') and e.get('diffG') not in (None, '-1') and e.get('diffO') != e.get('diffG'):
                flag(f'{code}: options difficulty {e.get("diffO")} != game globals {e.get("diffG")} after start')
            scn = e.get('scn', '-')
            if scn != '-' and scn != f'{e.get("camp")}/{e.get("map")}':
                flag(f'{code}: scenario tag {scn} != options {e.get("camp")}/{e.get("map")}')
            continue
        code = cur.get(f)
        if ev == 'change' and e.get('src') == 'checkpoint' and e.get('mode') == '1' and e.get('map') is not None:
            pending_ckpt[f] = True
            cc = code_of(_int(e.get('map'))) if _int(e.get('map')) in by_map else None
            if cc:
                block(cc)['checkpoint_continues'] += 1
        if ev == 'change' and e.get('quit') == '1' and code:
            block(code)['quits'] += 1
        if ev in ('revert', 'restart', 'won', 'title', 'died', 'erase', 'segment') and not code:
            flag(f'{ev} before any start line (hooks attached mid-mission or file cut)')
            code = cur[f] = 'unknown_mission'
        if ev == 'revert':
            block(code)['reverts'] += 1
        elif ev == 'restart':
            block(code)['restarts'] += 1
        elif ev == 'won':
            b = block(code)
            w = {'first': e.get('first') == '1', 'src': e.get('src'), 'counts': e.get('counts') == '1', 'time': _int(e.get('time')),
                 'ret': e.get('ret'), 'mapgate': e.get('mapgate')}
            b['wons'].append(w)
            if in_ff.get(f):
                continue   # Firefight: listed, never a completion
            if w['counts']:
                b['completions'] += 1
                if not w['time']:
                    flag(f'{code}: completion (src=script) with win time {w["time"]}: expected non-zero')
            elif w['first'] and w['src'] == 'forced':
                b['forced_ends'] += 1
                flag(f'{code}: forced game end (src=forced, ret {w["ret"]}, win time {w["time"]}): not a completion; note what the player did')
            elif w['first']:
                flag(f'{code}: first won with src={w["src"]} counts=0 (mapgate={w["mapgate"]}, ret {w["ret"]})')
            if e.get('mapgate') == '0':
                flag(f'{code}: won line with mapgate=0 on a campaign start')
            if b['completions'] > 1:
                flag(f'{code}: {b["completions"]} completions folded (one per load expected: separate files or loads?)')
        elif ev == 'title':
            b = block(code)
            b['title_calls'] += 1
            if e.get('chapter') == '1':
                b['chapters'].append(e.get('post'))
        elif ev == 'segment':
            block(code)['segments'].append(e.get('name'))
        elif ev in ('died', 'erase'):
            b = block(code)
            label = _actor_label(e)
            if e.get('salt') == 'bad':
                flag(f'{code}: actor salt mismatch on {ev} (stride/array layout wrong?)')
            if in_ff.get(f):   # Firefight deaths are not campaign kills
                b['firefight_lines'] += 1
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
    sk = res['skulls'] = {'starts': [], 'enables': [], 'wins': [], 'single_bit': {}}
    for e in events:
        ev = e.get('ev')
        if ev == 'skullstart':   # SK2 F1 / F2 / F2b and the SK4 lock outcome (one line per game_start)
            opts, new, post, cp, pre = (_hex(e.get(k)) for k in ('skullopts', 'skull_new', 'gskull_post', 'gcopy', 'gskull_pre'))
            sk['starts'].append({k: e.get(k) for k in ('kind', 'map', 'force', 'tier', 'items', 'layout', 'skullopts', 'skull_new', 'gskull_pre', 'gskull_post', 'gcopy')})
            if opts and opts & (opts - 1) == 0:   # exactly one skull on in the menu: that bit is the MCC menu -> options layout of the skull being tested (R1 / R2)
                sk['single_bit'].setdefault(str(opts.bit_length() - 1), []).append(e.get('map'))
            want = new if new is not None else opts   # the apply is an assignment (R2): G holds what the options carried into the original
            if post is not None and want is not None and post != want:
                flag(f'skull start map={e.get("map")}: G+0x1EAC8 {e.get("gskull_post")} != the options we started with {want:x} (the apply is not a plain copy: R2)')
            if post is not None and cp is not None and post != cp:
                flag(f'skull start map={e.get("map")}: the second copy G+0x1E8 {e.get("gcopy")} != G+0x1EAC8 {e.get("gskull_post")} (QA SK0 m2)')
            if e.get('force') not in (None, 'none', 'written', 'logonly'):
                flag(f'skull lock map={e.get("map")}: nothing written, reason {e.get("force")}')
            if e.get('force') == 'written' and new is not None and post is not None and post != new:
                flag(f'skull lock map={e.get("map")}: wrote {e.get("skull_new")} but the game started with {e.get("gskull_post")}')
        elif ev == 'skull_enable':   # SK2 F3: before ^ after is the bit that changed
            b, a = _hex(e.get('before')), _hex(e.get('after'))
            sk['enables'].append({'fn': e.get('fn'), 'map': e.get('map'), 'before': e.get('before'), 'after': e.get('after'),
                                  'changed': f'{b ^ a:x}' if b is not None and a is not None else '-'})
        elif ev == 'skullwin':   # SK2 F4b: the run-check rule S & W on a real win
            s, w, a = (_hex(e.get(k)) for k in ('skull_start', 'skull_win', 'skull_and'))
            sk['wins'].append({k: e.get(k) for k in ('map', 'counts', 'sent', 'run', 'runsent', 'on', 'skull_start', 'skull_win', 'skull_and', 'diffG', 'gtype')})
            if None not in (s, w, a) and (s & w) != a:
                flag(f'skullwin map={e.get("map")}: skull_and {e.get("skull_and")} != skull_start & skull_win')
    shell = collections.Counter(e.get('msg') for e in events if e.get('ev') == 'shell')
    res['shell'] = dict(sorted(shell.items(), key=lambda kv: (kv[0] is None, kv[0])))
    return res


def render(res):
    L = ['events: ' + ', '.join(f'{k}={v}' for k, v in sorted(res['events'].items()))]
    for i in res['installs']:
        L.append(f"install pass {i['pass']}: on={i['on']} off={i['off']}")
    for code, b in sorted(res['missions'].items()):
        if code == FIREFIGHT:
            L.append(f"{FIREFIGHT}: starts={b['starts']} lines={b['firefight_lines']} maps={b.get('firefight_maps', {})} {b['gtypes']} "
                     f"won lines={len(b['wons'])} (not counted as campaign)")
            continue
        L.append(f"{code}: loads={b['loads']} {b['diffs']} resets={b['resets']} checkpoint_continues={b['checkpoint_continues']} "
                 f"reverts={b['reverts']} restarts={b['restarts']} quits={b['quits']} completions={b['completions']} forced_ends={b['forced_ends']}")
        if b['wons']:
            L.append('  won: ' + ', '.join(f"{'first' if w['first'] else 'repeat'} src={w['src']} counts={int(w['counts'])} time={w['time']}" for w in b['wons']))
        if b['title_calls']:
            L.append(f"  titles: {b['title_calls']} calls, chapters due: {', '.join(str(c) for c in b['chapters']) or '-'}")
        if b['segments']:
            L.append('  segments: ' + ', '.join(str(x) for x in b['segments']))
        for k in ('kills', 'script_kills', 'erases'):
            if b[k]:
                total = f", {b['erase_total']} in all by the running count" if k == 'erases' else ''
                L.append(f'  {k} (lines {sum(b[k].values())}{total}): ' + ', '.join(f'{n} x{c}' for n, c in b[k].items()))
        if b['unknown_deaths']:
            L.append(f"  unknown-kind deaths: {b['unknown_deaths']}")
    sk = res.get('skulls', {})
    for s in sk.get('starts', []):
        L.append('skull start: ' + ' '.join(f'{k}={v}' for k, v in s.items()))
    if sk.get('single_bit'):
        L.append('single-skull starts (set bit of options+0x1D8 -> maps): ' + ', '.join(f'bit {b}: {m}' for b, m in sorted(sk['single_bit'].items(), key=lambda kv: int(kv[0]))))
    for s in sk.get('enables', []):
        L.append('skull_enable: ' + ' '.join(f'{k}={v}' for k, v in s.items()))
    for s in sk.get('wins', []):
        L.append('skull win: ' + ' '.join(f'{k}={v}' for k, v in s.items()))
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
