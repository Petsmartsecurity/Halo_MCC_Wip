"""Halo 2 MCC mission + chapter table (ADR-004, 8.H2.6a) -> data/halo2/missions.json. Read-only on the MCC install.
Usage: python -I build_missions.py <MCC dir> <out.json> [--check]

Missions: <MCC>/data/BuiltInData/Halo2.json "CampaignMaps" (MCC menu order, line-comments stripped; LegacyMapName is the
map file, BuiltInMapId gives the display name). Chapters: scenario "Cutscene Titles" (scnr+0x1F0, element 0x24, name
stringid at +0, justification +0xC, font +0xE; upstream/Assembly Plugins/Halo2MCC/scnr.xml:2143). Text: the scenario's
"Chapter Title Text" unic (scnr+0x200, scnr.xml:2182): its tag holds, per language, a range {i16 start, i16 count} at
+0x10 (Blamite Halo2MCC Layouts_Core.xml:112-118) into the map's global English string table (matg+0x190, per language
{count, data size, index offset, data offset}, index = {stringid, offset} pairs; Core.xml:73-90 / SecondGenLanguage.cs).
Pointers there are absolute offsets in the decompressed image (checked on all 15 maps). Scripts: scnr Scripts +0x1B8
(0x28 B: name, type i16 @+0x20, root datum @+0x24), expression table +0x238 ({count, offset}, 0x14 B nodes: salt u16,
opcode u16, value type i16, node type i16, next datum, string offset, value; Core Scenario.xml:42-50; a script call is a type-10 node whose opcode is
the script index, a wake argument a type-9 node of value type 0x0A whose value low 16 bits are the script index), string data +0x1B0.
A function call is a group node (type 8) whose child is the name node (type 9, string = function name) followed by its
arguments through `next`; a cutscene_title argument node has value type 0x10 and the title index in its low 16 bits.
"""
import importlib.util, json, pathlib, struct, sys

_spec = importlib.util.spec_from_file_location('h2_maplib', pathlib.Path(__file__).with_name('maplib.py'))
maplib = sys.modules.get('h2_maplib') or importlib.util.module_from_spec(_spec)
if 'h2_maplib' not in sys.modules:
    sys.modules['h2_maplib'] = maplib
    _spec.loader.exec_module(maplib)
H2Map = maplib.H2Map

TITLES = (0x1F0, 0x24)          # scnr.xml:2143
CHAPTER_TEXT = 0x200            # tagRef {class, id}; id at +4
SCRIPT_STRINGS = 0x1B0          # {size, offset}
SCRIPTS = (0x1B8, 0x28)
EXPRS = 0x238                   # {count, offset}; 0x14 B nodes
MATG_LANGS = 0x190              # 9 x 0x1C B; language 0 = English
NODE_GROUP, NODE_CALL, NODE_SCRIPT_CALL = 8, 9, 10
VT_SCRIPT, VT_CUTSCENE_TITLE = 0x0A, 0x10   # H2MCC_2023Jul_Scripting.xml type table (cutscene_title opcode 0x10)
SET_TITLE = ('cinematic_set_title', 'cinematic_set_title_delayed')   # opcodes 0x232 / 0x233
FONT_SUBTITLE = 9               # scnr.xml:2146-2158 Font enum: chapter titles use Subtitle Font, captions Title Font (2)
FONTS = {2: 'Title Font', 9: 'Subtitle Font'}
SCRIPT_AUTO = (0, 2, 5)         # startup, continuous, command script (started by AI placement/orders): not woken
CUTSCENE = {'00a_introduction'}  # ADR-004 decision 2: The Heretic is a cutscene (no Access item, no checks)
NULL = 0xFFFFFFFF
MAX_K = 9                       # type block 10 slots (ADR-004 decision 1)
# FROZEN title indices in k order: k is a released ID, so it never moves (QA 8.H2.6 M3). Append only; a title that
# becomes a chapter later takes the next k after these, whatever its title index.
K_ORDER = {
    '01a_tutorial': [0],
    '01b_spacestation': [0, 1, 2, 3],
    '03a_oldmombasa': [0, 1, 2],
    '03b_newmombasa': [0, 3, 4],
    '04a_gasgiant': [0, 1],
    '04b_floodlab': [0, 1, 2],
    '05a_deltaapproach': [0, 1, 2],
    '05b_deltatowers': [0, 1, 3],
    '06a_sentinelwalls': [0, 1, 2],
    '06b_floodzone': [0, 1, 2, 3],
    '07a_highcharity': [0],
    '08a_deltacliffs': [0, 1, 2],
    '07b_forerunnership': [0, 1, 2, 3],
    '08b_deltacontrol': [0, 1, 2],
}
VARIANTS = {'03b_newmombasa': [1, 2]}   # per-difficulty titles shown by one script (with title 0): one chapter slot


def strip_line_comments(text):
    """Halo2.json has // comments (and none inside strings that matter); a string-aware scan keeps URLs intact."""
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
    raw = (pathlib.Path(mcc) / 'data' / 'BuiltInData' / 'Halo2.json').read_bytes().decode('utf-8-sig')
    return json.loads(strip_line_comments(raw))['CampaignMaps']


def display_name(map_id):
    pre = '_map_id_halo2_'
    if not map_id.startswith(pre):
        raise ValueError(map_id)
    return map_id[len(pre):].replace('_', ' ').title()


class Scenario:
    def __init__(self, path):
        self.m = m = H2Map(path)
        self.img = m.image
        self.sc = m.scnr()
        self.base = m.tag_base(self.sc)
        n, buf, _, tab = struct.unpack_from('<IIII', self.img, 0x30)   # stringid table (enum_actors.Mission)
        self.sid_buf, self.sid_tab = buf, tab

    def stringid(self, v):
        ln, ix = v >> 24, v & 0xFFFFFF
        off = struct.unpack_from('<I', self.img, self.sid_tab + 4 * ix)[0]
        return self.img[self.sid_buf + off:self.sid_buf + off + ln].decode('latin1')

    def english_text(self):
        """{stringid: text} of the Chapter Title Text unic, English only; {} if the scenario has none."""
        img = self.img
        uid = struct.unpack_from('<I', img, self.base + CHAPTER_TEXT + 4)[0]
        tags = [t for t in self.m.tags if t['id'] == uid and t['cls'] == 'unic']
        if not tags:
            return {}
        start, count = struct.unpack_from('<HH', img, self.m.tag_base(tags[0]) + 0x10)
        (g,) = self.m.find('matg')
        _, _, idx, dat = struct.unpack_from('<4I', img, self.m.tag_base(g) + MATG_LANGS)
        out = {}
        for k in range(start, start + count):
            sid, off = struct.unpack_from('<II', img, idx + 8 * k)
            end = img.index(b'\0', dat + off)
            out[sid] = img[dat + off:end].decode('utf-8')
        return out

    def titles(self):
        out = []
        for i, e in enumerate(self.m.elements(self.sc, *TITLES)):
            sid, = struct.unpack_from('<I', e, 0)
            just, font = struct.unpack_from('<HH', e, 0xC)
            out.append({'i': i, 'sid': sid, 'name': self.stringid(sid), 'justification': just, 'font': font})
        return out

    def scripts(self):
        """(script list [{name, type, root, idx}], nodes, owners {node index: set(script idx)}, string-lookup fn)."""
        img, m, sc = self.img, self.m, self.sc
        size, saddr = struct.unpack_from('<II', img, self.base + SCRIPT_STRINGS)
        strs = img[m.index_off + saddr:m.index_off + saddr + size]

        def S(o):
            e = strs.find(b'\0', o)
            return strs[o:e].decode('latin1') if 0 <= o < len(strs) and e >= 0 else None
        ec, ea = m.reflexive(sc, EXPRS)
        nodes = [struct.unpack_from('<HHhhIII', img, ea + 0x14 * q) for q in range(ec)]
        sn, sa = m.reflexive(sc, SCRIPTS[0])
        scripts = []
        for si in range(sn):
            b = sa + SCRIPTS[1] * si
            name = img[b:b + 0x20].split(b'\0')[0].decode('latin1')
            typ, _, root = struct.unpack_from('<hhI', img, b + 0x20)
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

    def title_scripts(self, n_titles):
        """{title index: sorted names of the scripts that are reachable and call cinematic_set_title on it}, and the
        names of scripts calling it from a script that never starts."""
        scripts, nodes, owners, S = self.scripts()
        refs = {}   # script idx -> set(script idx that references it: wake / call)
        for q, nd in enumerate(nodes):   # (wake <script>); sleep_forever takes the same argument type and starts nothing
            if nd[3] != NODE_CALL or S(nd[5]) != 'wake' or nd[4] == NULL:
                continue
            arg = nodes[nd[4] & 0xFFFF]
            if arg[3] == NODE_CALL and arg[2] == VT_SCRIPT and arg[6] != NULL and (arg[6] & 0xFFFF) < len(scripts):
                for t in owners.get(q, set()):
                    refs.setdefault(arg[6] & 0xFFFF, set()).add(t)
        for q, nd in enumerate(nodes):   # script call (static script): node type 10, opcode = script index
            if nd[3] == NODE_SCRIPT_CALL and nd[1] < len(scripts):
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
            if nd[3] != NODE_CALL or S(nd[5]) not in SET_TITLE or nd[4] == NULL:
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


def assign_k(code, rec):
    """Number the non-excluded titles: K_ORDER's position first, then any new title after them (append-only)."""
    order = list(K_ORDER.get(code, ()))
    live = [c['title_index'] for c in rec if c['exclude'] is None]
    gone = [t for t in order if t not in live]
    if gone:
        raise ValueError(f'{code}: released chapter title(s) {gone} are now excluded')
    order += [t for t in live if t not in order]
    if len(order) > MAX_K:
        raise ValueError(f'{code}: more than {MAX_K} chapters')
    for c in rec:
        if c['exclude'] is None:
            c['k'] = order.index(c['title_index']) + 1


def mission(n, entry, maps_dir):
    code = entry['LegacyMapName']
    sc = Scenario(maps_dir / (code + '.map'))
    text = sc.english_text()
    titles = sc.titles()
    used, dead = sc.title_scripts(len(titles))
    rec = []
    for t in titles:
        raw = text.get(t['sid'])
        shown = raw is not None and raw.strip() != ''
        c = {'title_index': t['i'], 'stringid_name': t['name'],
             'text': raw.strip() if shown else humanize(t['name']),
             'text_source': 'unic' if shown else 'stringid',
             'font': FONTS.get(t['font'], t['font']), 'shown_by': used.get(t['i'], []), 'k': None,
             'exclude': None}
        c['used'] = bool(used.get(t['i']))
        if t['font'] != FONT_SUBTITLE:
            c['exclude'] = 'caption: cutscene location/date text (font %s, not the Subtitle Font chapter titles use)' % c['font']
        elif not shown:
            c['exclude'] = 'blank: no English text'
        elif not c['used']:
            c['exclude'] = ('unused: its script %s is never started (no wake or call from any reachable script)'
                            % '/'.join(dead[t['i']]) if t['i'] in dead else 'unused: no cinematic_set_title shows it')
        rec.append(c)
    # one chapter slot can have per-difficulty titles shown by the same script (03b): keep the lowest index, list the rest
    first = {}
    for c in rec:
        if c['exclude'] is None:
            key = tuple(c['shown_by'])
            if key in first:
                if c['title_index'] not in VARIANTS.get(code, ()):
                    raise ValueError(f'{code}: title {c["title_index"]} shares a script; chapter or variant?')
                p = first[key]
                p.setdefault('variants', []).append(c['title_index'])
                c['exclude'] = 'variant: shown by the same script as title %d (difficulty variant)' % p['title_index']
            else:
                first[key] = c
    assign_k(code, rec)
    return {'n': n, 'code': code, 'legacy_map_id': entry['LegacyMapId'], 'map_id': entry['BuiltInMapId'],
            'name': display_name(entry['BuiltInMapId']), 'cutscene': code in CUTSCENE, 'chapters': rec}


RULE = ('Chapter = scenario cutscene title with the Subtitle Font, non-blank English text, shown by cinematic_set_title '
        '(or _delayed) from a script that is reachable (startup/continuous, or woken/called from a reachable script). '
        'Titles shown by one script (per-difficulty variants) share the chapter slot of the lowest title index; k (1..9) is '
        'frozen in K_ORDER and append-only. Everything else carries an exclude reason.')


def build(mcc):
    maps_dir = pathlib.Path(mcc) / 'halo2' / 'h2_maps_win64_dx11'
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
        print(m['n'], m['code'], m['name'], [(c['k'], c['text']) for c in m['chapters'] if c['k']])
