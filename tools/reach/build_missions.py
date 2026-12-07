"""Halo: Reach MCC mission + chapter table -> data/reach/missions.json. Read-only on the MCC install.
Usage: python -I build_missions.py <MCC dir> <out.json> [--check]

Missions: <MCC>/data/BuiltInData/HaloReach.json "CampaignMaps" (12 entries, MCC order). Chapters: calls of the script
f_hud_chapter(string_id) (reach-scoping section 5; the chapter card is shown by chud_show_screen_chapter_title, NOT by
cinematic_set_title), text from the English locale table of the map (utf-8). Script layout (Assembly ReachMCC/scnr.xml): Scripts
+0x430 (0x18 B: stringid name, type i16 +4, root datum +8), Script Expressions +0x504 (0x18 B nodes, same shape as H3: salt u16,
opcode u16, value type u16, node type u16 (8 group, 9 function/name, 10 script call), next datum u32, string offset u32, value u32),
script strings dataref +0x41C (ptr at +0xC, +0x50000000). A chapter call is a type-9 node named f_hud_chapter whose next node is a
string_id literal (value type 11); a wake argument is a type-9 node of value type 10 with the script index in the low 16 bits of its value.
Reachability (H): startup/continuous/command scripts are live; a script is live if a live script wakes or calls it.
"""
import importlib.util, json, pathlib, struct, sys

_spec = importlib.util.spec_from_file_location('reach_maplib', pathlib.Path(__file__).with_name('maplib.py'))
maplib = sys.modules.get('reach_maplib') or importlib.util.module_from_spec(_spec)
if 'reach_maplib' not in sys.modules:
    sys.modules['reach_maplib'] = maplib
    _spec.loader.exec_module(maplib)
ReachMap = maplib.ReachMap


def _load(name):
    p = pathlib.Path(__file__).resolve().parents[1] / 'shared' / (name + '.py')
    spec = importlib.util.spec_from_file_location(name, p)
    mod = sys.modules.get(name) or importlib.util.module_from_spec(spec)
    if name not in sys.modules:
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


mc = _load('missions_common')
sw = _load('scnr_script_walk')

SCRIPTS = (0x430, 0x18)
EXPRS = 0x504
SCRIPT_STRINGS = 0x41C
MATG_LOCALE = 24
NODE_GROUP, NODE_CALL, NODE_SCRIPT_CALL = 8, 9, 10
VT_SCRIPT, VT_STRING_ID, VT_INVALID = 10, 11, 0xBABA
SCRIPT_AUTO = (0, 2, 4)          # startup, continuous, command script
NULL = 0xFFFFFFFF
MAX_K = 9
CHAPTER_FN = 'f_hud_chapter'
# Cutscene-class (no AI, no checks; QUESTIONS #22): Noble Actual, Credits. Lone Wolf is always open without checks under #22 (A): pool False.
CUTSCENE = {'m05', 'm70_a'}
NOT_IN_POOL = {'m05': 'cutscene-class', 'm70_a': 'cutscene-class', 'm70_bonus': 'QUESTIONS #22 (A): Lone Wolf is always open, no checks'}
# FROZEN chapter order per map: string-id names in k order (ADR-007 D1: chapter = B + 10 + k), keyed by (map, string name) because the
# stringid VALUE differs per map. Append only. Frozen 2026-12-02 (8.REACH.2) from the first generation, in the scoping-doc order.
K_ORDER = {
    'm10': ('chapter_01', 'chapter_02', 'chapter_03'),
    'm20': ('ct_courtyard', 'ct_valley', 'ct_return', 'ct_sword'),
    'm30': ('ct_quiet', 'ct_mule', 'ct_settlement'),
    'm35': ('chapter_01', 'chapter_02', 'chapter_03'),
    'm45': ('ct_beach', 'ct_wafer', 'ct_corvette'),         # ct_corvette_alt = same text: a variant of ct_corvette (QUESTIONS #23)
    'm50': ('ct_act1', 'ct_act2', 'ct_act3'),
    'm52': ('ct_start', 'ct_final'),
    'm60': ('ct_start', 'ct_courtyard', 'ct_ice_cave'),
    'm70': ('ct_dirtroad', 'ct_blockade', 'ct_wall', 'ct_platform'),
    'm70_bonus': ('ct_hill',),
}
# QUESTIONS #22: the MCC ids title-case badly. Frozen at first release. The Pillar of Autumn is "(Reach)" because the apworld's mission
# names are unique across games and Halo CE already has "The Pillar of Autumn" (as H3's final is "Halo (Halo 3)", ADR-007).
NAME_OVERRIDE = {'_map_id_haloreach_oni_sword_base': 'ONI Sword Base', '_map_id_haloreach_tip_of_the_spear': 'Tip of the Spear',
                 '_map_id_haloreach_long_night_of_solace': 'Long Night of Solace',
                 '_map_id_haloreach_the_pillar_of_autumn': 'The Pillar of Autumn (Reach)',
                 '_map_id_haloreach_the_pillar_of_autumn_credits': 'Credits'}


def campaign(mcc):
    return mc.campaign(mcc, 'HaloReach.json')


def display_name(map_id):
    return mc.display_name('_map_id_haloreach_', map_id, NAME_OVERRIDE)


class Scenario:
    def __init__(self, path):
        self.m = m = path if isinstance(path, ReachMap) else ReachMap(path)
        self.sc = m.scnr()
        self.base = self.sc['off']

    def english(self):
        return sw.english(self.m, MATG_LOCALE, 'utf-8')

    def scripts(self):
        m, sc = self.m, self.sc
        size, _, _, p, _ = struct.unpack_from('<5I', m.m, self.base + SCRIPT_STRINGS)
        sbase = m.v2f(m.expand(p))

        def S(o):
            return m.cstr(sbase + o, 128) if 0 <= o < size else None
        ec, ea = m.block(sc, EXPRS)
        nodes = [struct.unpack_from('<HHHHIIII', m.m, ea + 0x18 * q) for q in range(ec)]
        sn, sa = m.block(sc, SCRIPTS[0])
        scripts = []
        for si in range(sn):
            sid, typ, _ret, root = struct.unpack_from('<IhhI', m.m, sa + SCRIPTS[1] * si)
            scripts.append({'idx': si, 'name': m.stringid(sid), 'type': typ, 'root': root})
        owners = sw.script_owners(scripts, nodes, follow_types=(NODE_GROUP, NODE_SCRIPT_CALL))
        return scripts, nodes, owners, S

    def chapter_calls(self):
        """([{'sid', 'name', 'live': [script names], 'dead': [script names]}], dynamic call count). One entry per call site."""
        scripts, nodes, owners, S = self.scripts()
        refs = {}
        for q, nd in enumerate(nodes):
            if nd[2] == VT_INVALID or nd[3] != NODE_CALL or nd[4] == NULL or S(nd[5]) != 'wake':
                continue
            arg = nodes[nd[4] & 0xFFFF]
            if arg[3] == NODE_CALL and arg[2] == VT_SCRIPT and (arg[6] & 0xFFFF) < len(scripts):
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
        calls, dynamic = [], 0
        for q, nd in enumerate(nodes):
            if nd[2] == VT_INVALID or nd[3] != NODE_CALL or nd[4] == NULL or S(nd[5]) != CHAPTER_FN:
                continue
            arg = nodes[nd[4] & 0xFFFF]
            if arg[3] != NODE_CALL or arg[2] != VT_STRING_ID:
                dynamic += 1
                continue
            own = owners.get(q, set())
            calls.append({'sid': arg[6], 'name': self.m.stringid(arg[6]),
                          'live': sorted(scripts[t]['name'] for t in own if t in live),
                          'dead': sorted(scripts[t]['name'] for t in own if t not in live)})
        return calls, dynamic


def mission(n, entry, maps_dir):
    code = entry['LegacyMapName']
    sc = Scenario(maps_dir / (code + '.map'))
    try:
        text = sc.english()
        calls, dynamic = sc.chapter_calls()
    finally:
        sc.m.close()
    by = {}
    for c in calls:
        e = by.setdefault(c['name'], {'sid': c['sid'], 'live': set(), 'dead': set()})
        e['live'].update(c['live']); e['dead'].update(c['dead'])
    rec = []
    for name in sorted(by, key=lambda x: (K_ORDER.get(code, ()).index(x) if x in K_ORDER.get(code, ()) else 99, x)):
        e = by[name]
        raw = text.get(e['sid'])
        shown = raw is not None and raw.strip() != ''
        c = {'stringid_name': name, 'sid': e['sid'], 'text': raw.strip() if shown else name.replace('_', ' ').title(),
             'text_source': 'locale' if shown else 'stringid', 'shown_by': sorted(e['live']), 'reachable': bool(e['live']),
             'k': None, 'exclude': None, 'variants': []}
        if not shown:
            c['exclude'] = 'blank: no English text'
        elif not e['live']:
            c['exclude'] = 'unreachable: its scripts (%s) are never started' % '/'.join(sorted(e['dead']))
        rec.append(c)
    # duplicates (same text): the first in K_ORDER/appearance is the chapter, the others are its variants (QUESTIONS #23)
    firsts = {}
    for c in rec:
        if c['exclude'] is None:
            f = firsts.setdefault(c['text'], c)
            if f is not c:
                f['variants'].append(c['stringid_name'])
                c['exclude'] = 'duplicate: same text as %s (one chapter, QUESTIONS #23)' % f['stringid_name']
    order = list(K_ORDER.get(code, ()))
    order += [c['stringid_name'] for c in rec if c['exclude'] is None and c['stringid_name'] not in order]
    if len(order) > MAX_K:
        raise ValueError(f'{code}: more than {MAX_K} chapters')
    for c in rec:
        if c['exclude'] is None:
            c['k'] = order.index(c['stringid_name']) + 1
    return {'n': n, 'code': code, 'legacy_map_id': entry['LegacyMapId'], 'map_id': entry['BuiltInMapId'],
            'name': display_name(entry['BuiltInMapId']), 'cutscene': code in CUTSCENE, 'pool': code not in NOT_IN_POOL,
            'pool_note': NOT_IN_POOL.get(code), 'dynamic_chapter_calls': dynamic, 'chapters': rec}


RULE = ('Chapter = a literal-argument call f_hud_chapter(string_id) in a reachable script (startup/continuous/command, or woken/called '
        'from a reachable script), non-blank English locale text. Two string ids with the same text on one map are ONE chapter '
        '(first = chapter, others in its `variants`, excluded as duplicate). k (1..9) follows K_ORDER keyed by (map, string name) '
        '(frozen, append-only). pool=false missions (cutscene-class, Lone Wolf under QUESTIONS #22 A) get no Access/Complete/chapter '
        'locations; chapters are still listed for a later B/C answer. Skulls out of the first release (QUESTIONS #23).')


def build(mcc):
    maps_dir = pathlib.Path(mcc) / 'haloreach' / 'maps'
    return {'rule': RULE, 'missions': [mission(n, e, maps_dir) for n, e in enumerate(campaign(mcc), 1)]}


to_json = mc.to_json


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--check']
    text = to_json(build(args[0])).encode('utf-8')
    out = pathlib.Path(args[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    rc = mc.write_or_check(text, out, '--check' in sys.argv)
    if rc or '--check' in sys.argv:
        sys.exit(rc)
    for m in json.loads(text)['missions']:
        print(m['n'], m['code'], m['name'], [(c['k'], c['text']) for c in m['chapters'] if c['k']],
              'excl:', [(c['stringid_name'], c['exclude'][:30]) for c in m['chapters'] if c['exclude']])
