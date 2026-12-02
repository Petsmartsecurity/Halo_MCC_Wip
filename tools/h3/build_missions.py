"""Halo 3 MCC mission + chapter table -> data/halo3/missions.json. Read-only on the MCC install.
Usage: python -I build_missions.py <MCC dir> <out.json> [--check]

Missions: <MCC>/data/BuiltInData/Halo3.json "CampaignMaps" (MCC menu order; LegacyMapName is the map file, BuiltInMapId
gives the display name). Chapters: scenario "Cutscene Titles" (scnr+0x440, element 0x28, name stringid at +0, font +0x10;
upstream/Assembly Plugins/Halo3MCC/scnr.xml:4331). Text: the English locale table of the map (matg+24, per language
{count, size, indices offset, strings offset}, 80 B apart; indices {stringid, offset} are section-3 addresses; R
Common/Gen3/LocaleIndex.cs:16-37,91-130, MccHalo3/CacheFileU6.cs:36-39), keyed by the title's stringid value.
Scripts: scnr Scripts +0x3EC (0x34 B: name, type i16 @+0x20, root datum @+0x24; scnr.xml:3977-4010), Script Expressions
+0x49C (0x18 B nodes: salt u16, opcode u16, value type u16, node type u16 (8 group, 9 call/name, 10 script call), next datum
u32, string offset u32, value u32, +0x14 u32; scnr.xml:4491-4500; same node shape as H2), script strings dataRef +0x3D8
({size u32, ?, ?, ptr>>2 at +0xC, ?}). A cinematic_set_title argument node has value type 0x10 and the title index in
its low 16 bits (V on 010_jungle).
"""
import importlib.util, json, pathlib, struct, sys

_spec = importlib.util.spec_from_file_location('h3_maplib', pathlib.Path(__file__).with_name('maplib.py'))
maplib = sys.modules.get('h3_maplib') or importlib.util.module_from_spec(_spec)
if 'h3_maplib' not in sys.modules:
    sys.modules['h3_maplib'] = maplib
    _spec.loader.exec_module(maplib)
H3Map = maplib.H3Map

TITLES = (0x440, 0x28)
SCRIPTS = (0x3EC, 0x34)
EXPRS = 0x49C
SCRIPT_STRINGS = 0x3D8
MATG_LOCALE = 24                 # CacheFileU6.cs:36-39 (build >= U12; 464 before)
NODE_GROUP, NODE_CALL, NODE_SCRIPT_CALL = 8, 9, 10
VT_SCRIPT, VT_CUTSCENE_TITLE, VT_INVALID = 0x0A, 0x10, 0xBABA
SET_TITLE = ('cinematic_set_title', 'cinematic_set_title_delayed')
SCRIPT_AUTO = (0, 2, 4)          # startup, continuous, command script (started by AI placement/orders): not woken
NULL = 0xFFFFFFFF
MAX_K = 9
CUTSCENE = {'005_intro', '130_epilogue'}      # no AI / no gameplay (0 or 1 squads; V in data/halo3/actors.json)
# FROZEN title indices in k order: k is a released ID (ADR-007 D1: chapter = 300000 + 1000*n + 10 + k), so it never moves.
# Append only. Frozen 2026-12-01 (8.H3.B1) from the first generation; The Storm skips idx 1 ("Think Big" is an objective).
K_ORDER = {
    '010_jungle': (0, 1, 2),
    '020_base': (0, 1, 2),
    '030_outskirts': (0, 1),
    '040_voi': (0, 2),
    '050_floodvoi': (0, 1, 2),
    '070_waste': (0, 1, 2),
    '100_citadel': (0, 1, 2, 3),
    '110_hc': (0, 1),
    '120_halo': (0, 1),
}
# Mission names are the MCC names, except where a name would read ambiguously in a multi-game slot (ADR-007 D2, user 2026-12-01).
NAME_OVERRIDE = {'_map_id_halo3_halo': 'Halo (Halo 3)'}


def strip_line_comments(text):
    out, i, in_str = [], 0, False
    while i < len(text):
        c = text[i]
        if in_str:
            out.append(c)
            if c == chr(92):
                out.append(text[i + 1]); i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True; out.append(c)
        elif text.startswith('//', i):
            while i < len(text) and text[i] != '\n':
                i += 1
            continue
        else:
            out.append(c)
        i += 1
    return ''.join(out)


def campaign(mcc):
    raw = (pathlib.Path(mcc) / 'data' / 'BuiltInData' / 'Halo3.json').read_bytes().decode('utf-8-sig')
    return json.loads(strip_line_comments(raw))['CampaignMaps']


def display_name(map_id):
    pre = '_map_id_halo3_'
    if not map_id.startswith(pre):
        raise ValueError(map_id)
    if map_id in NAME_OVERRIDE:
        return NAME_OVERRIDE[map_id]
    return map_id[len(pre):].replace('_', ' ').title()


class Scenario:
    def __init__(self, path):
        self.m = m = path if isinstance(path, H3Map) else H3Map(path)
        self.sc = m.scnr()
        self.base = self.sc['off']

    def english(self):
        """{stringid value: text} of the English locale table (language 0)."""
        m = self.m
        (g,) = m.find('matg')
        cnt, _size, io, so = struct.unpack_from('<4i', m.m, g['off'] + MATG_LOCALE)
        fio, fso = m.s2f(3, io), m.s2f(3, so)
        out = {}
        for i in range(cnt):
            sid, o = struct.unpack_from('<Ii', m.m, fio + 8 * i)
            if o >= 0 and sid not in out:
                out[sid] = m.cstr(fso + o, 4096)
        return out

    def titles(self):
        out = []
        for i, e in enumerate(self.m.elements(self.sc, *TITLES)):
            sid, = struct.unpack_from('<I', e, 0)
            font, = struct.unpack_from('<H', e, 0x10)
            out.append({'i': i, 'sid': sid, 'name': self.m.stringid(sid), 'font': font})
        return out

    def scripts(self):
        m, sc = self.m, self.sc
        size, _, _, p, _ = struct.unpack_from('<5I', m.m, self.base + SCRIPT_STRINGS)
        sbase = m.v2f(p << 2)

        def S(o):
            return m.cstr(sbase + o, 128) if 0 <= o < size else None
        ec, ea = m.block(sc, EXPRS)
        nodes = [struct.unpack_from('<HHHHIIII', m.m, ea + 0x18 * q) for q in range(ec)]
        sn, sa = m.block(sc, SCRIPTS[0])
        scripts = []
        for si in range(sn):
            b = sa + SCRIPTS[1] * si
            name = m.read(b, 0x20).split(b'\0')[0].decode('latin1')
            typ, _, root = struct.unpack_from('<hhI', m.m, b + 0x20)
            scripts.append({'idx': si, 'name': name, 'type': typ, 'root': root})
        owners = {}
        for s in scripts:
            stack = [s['root'] & 0xFFFF] if s['root'] != NULL else []
            seen = set()
            while stack:
                q = stack.pop()
                if q in seen or q >= ec:
                    continue
                seen.add(q)
                owners.setdefault(q, set()).add(s['idx'])
                nd = nodes[q]
                if nd[4] != NULL:
                    stack.append(nd[4] & 0xFFFF)
                if nd[3] == NODE_GROUP and nd[6] != NULL:
                    stack.append(nd[6] & 0xFFFF)
        return scripts, nodes, owners, S

    def allegiances(self):
        """Every ai_allegiance / ai_allegiance_remove call as {fn, a, b (team enum values), scripts, startup}; startup = owned by a
        startup-type script (type 0). Arguments are 'team' value nodes (low 16 bits = team enum value; V on all 11 maps)."""
        scripts, nodes, owners, S = self.scripts()
        out = []
        for q, nd in enumerate(nodes):
            if nd[2] == VT_INVALID or nd[3] != NODE_CALL or nd[4] == NULL:
                continue
            fn = S(nd[5])
            if fn not in ('ai_allegiance', 'ai_allegiance_remove', 'ai_allegiance_break'):
                continue
            a1 = nodes[nd[4] & 0xFFFF]
            a2 = nodes[a1[4] & 0xFFFF] if a1[4] != NULL else None
            own = sorted(owners.get(q, ()))
            out.append({'fn': fn, 'a': a1[6] & 0xFFFF, 'b': (a2[6] & 0xFFFF) if a2 else None,
                        'scripts': sorted(scripts[t]['name'] for t in own),
                        'startup': any(scripts[t]['type'] == 0 for t in own),
                        'mission_init': any(scripts[t]['type'] == 0 and scripts[t]['name'].startswith('mission_') for t in own)})
        return out

    def title_scripts(self, n_titles):
        """({title index: sorted names of reachable scripts that call cinematic_set_title on it}, same for never-started scripts)."""
        scripts, nodes, owners, S = self.scripts()
        refs = {}
        for q, nd in enumerate(nodes):
            if nd[2] == VT_INVALID or nd[3] != NODE_CALL or nd[4] == NULL or S(nd[5]) != 'wake':
                continue
            arg = nodes[nd[4] & 0xFFFF]
            if arg[3] == NODE_CALL and arg[2] == VT_SCRIPT and arg[6] != NULL and (arg[6] & 0xFFFF) < len(scripts):
                for t in owners.get(q, set()):
                    refs.setdefault(arg[6] & 0xFFFF, set()).add(t)
        for q, nd in enumerate(nodes):
            if nd[2] != VT_INVALID and nd[3] == NODE_SCRIPT_CALL and nd[1] < len(scripts):
                for t in owners.get(q, set()):
                    refs.setdefault(nd[1], set()).add(t)
        live = {s['idx'] for s in scripts if s['type'] in SCRIPT_AUTO}
        grew = True
        while grew:
            grew = False
            for target, srcs in refs.items():
                if target not in live and (srcs - {target}) & live:
                    live.add(target); grew = True
        used, dead = {}, {}
        for q, nd in enumerate(nodes):
            if nd[2] == VT_INVALID or nd[3] != NODE_CALL or nd[4] == NULL or S(nd[5]) not in SET_TITLE:
                continue
            arg = nodes[nd[4] & 0xFFFF]
            if arg[2] != VT_CUTSCENE_TITLE:
                raise ValueError(f'{S(nd[5])} argument is not a cutscene_title node')
            ti = arg[6] & 0xFFFF
            if ti >= n_titles:
                raise ValueError(f'title index {ti} out of range')
            for t in owners.get(q, ()):
                (used if t in live else dead).setdefault(ti, set()).add(scripts[t]['name'])
        return {k: sorted(v) for k, v in used.items()}, {k: sorted(v) for k, v in dead.items()}


def humanize(name):
    return name.replace('_', ' ').strip().title()


def mission(n, entry, maps_dir):
    code = entry['LegacyMapName']
    sc = Scenario(maps_dir / (code + '.map'))
    try:
        text = sc.english()
        titles = sc.titles()
        used, dead = sc.title_scripts(len(titles))
    finally:
        sc.m.close()
    rec = []
    for t in titles:
        raw = text.get(t['sid'])
        shown = raw is not None and raw.strip() != ''
        is_title = (t['name'] or '').startswith('title')
        c = {'title_index': t['i'], 'stringid_name': t['name'],
             'text': raw.strip() if shown else humanize(t['name'] or ''),
             'text_source': 'locale' if shown else 'stringid', 'font': t['font'],
             'shown_by': used.get(t['i'], []), 'k': None, 'exclude': None}
        c['used'] = bool(used.get(t['i']))
        if not is_title:
            c['exclude'] = 'objective: stringid name does not start with "title" (objective text, not a chapter title)'
        elif not shown:
            c['exclude'] = 'blank: no English text'
        elif not c['used']:
            c['exclude'] = ('unused: its script %s is never started' % '/'.join(dead[t['i']])
                            if t['i'] in dead else 'unused: no cinematic_set_title shows it')
        rec.append(c)
    order = list(K_ORDER.get(code, ()))
    live = [c['title_index'] for c in rec if c['exclude'] is None]
    order += [t for t in live if t not in order]
    if len(order) > MAX_K:
        raise ValueError(f'{code}: more than {MAX_K} chapters')
    for c in rec:
        if c['exclude'] is None:
            c['k'] = order.index(c['title_index']) + 1
    return {'n': n, 'code': code, 'legacy_map_id': entry['LegacyMapId'], 'map_id': entry['BuiltInMapId'],
            'name': display_name(entry['BuiltInMapId']), 'cutscene': code in CUTSCENE, 'chapters': rec}


RULE = ('Chapter = scenario cutscene title whose stringid name starts with "title", non-blank English locale text, shown by '
        'cinematic_set_title (or _delayed) from a script that is reachable (startup/continuous/command, or woken/called from a '
        'reachable script). k (1..9) follows K_ORDER (frozen by ADR-007; append-only). Everything else '
        'carries an exclude reason.')


def build(mcc):
    maps_dir = pathlib.Path(mcc) / 'halo3' / 'maps'
    return {'rule': RULE, 'missions': [mission(n, e, maps_dir) for n, e in enumerate(campaign(mcc), 1)]}


def to_json(data):
    return json.dumps(data, indent=1, sort_keys=True, ensure_ascii=True) + '\n'


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--check']
    text = to_json(build(args[0])).encode('utf-8')
    out = pathlib.Path(args[1])
    if '--check' in sys.argv:
        if not out.exists() or out.read_bytes() != text:
            print(f'DRIFT: {out} differs from the maps'); sys.exit(1)
        print('ok: missions.json up to date'); sys.exit(0)
    out.write_bytes(text)
    for m in json.loads(text)['missions']:
        print(m['n'], m['code'], m['name'], [(c['k'], c['text']) for c in m['chapters'] if c['k']],
              'unused/excl:', [(c['title_index'], c['stringid_name'], (c['exclude'] or '')[:12]) for c in m['chapters'] if c['exclude']][:6])
