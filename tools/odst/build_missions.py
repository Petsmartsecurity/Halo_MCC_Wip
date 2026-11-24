"""Halo 3: ODST (MCC) mission table -> data/odst/missions.json (step 8.ODST.0). Read-only on the MCC install.
Usage: python -I build_missions.py <MCC dir> <out.json> [--check]

Missions: <MCC>/data/BuiltInData/Halo3ODST.json "CampaignMaps" (MCC menu order; LegacyMapName = map file in
halo3odst/maps, BuiltInMapId = display name). Per map, from the scenario tag (cache reader tools/h3/maplib.py, which is
shared with Halo 3; ODST differs only in stringid index bits and the locale offset below):
  scnr +0x0/+0x1 map type / sub type (Assembly Plugins/ODSTMCC/scnr.xml:6-15), Squad Groups +0x3AC (0x28 B, :3712),
  Squads +0x3B8 (0x6C B, :3719), Zones +0x3C4 (:4306), Script Strings +0x418 (dataRef, pointer at +0xC, found
  empirically), Scripts +0x42C (0x34 B: name[32], type i16 @+0x20, :4607), Cutscene Titles +0x480 (0x28 B, name stringid
  @+0, :4997), Script Expressions +0x4DC (0x18 B nodes: salt u16, opcode u16, value type i16, flags i16, next datum,
  string offset, value, line i16; :5156-5270).
A call is a node of value type function_name (2) with flags&0x1f == 9 (primitive+parsed); its string is the function
name and its arguments follow through `next` (datum = low 16 bits). Title text: matg locale table, English, at matg
+24 + 80*lang (R/MccHalo3/CacheFileU6.cs:~100 ODST >= U7 LocaleIndex(24, 80, 12)); key = the raw stringid.
Chapter analogue: ODST has no chapter cards. Stable named progress points are `data_mine_set_mission_segment("name")`
calls (nodes of value type string, 9); they are emitted in script-expression order.
"""
import importlib.util, json, pathlib, re, struct, sys

_p = pathlib.Path(__file__).resolve().parents[1] / 'h3' / 'maplib.py'
_spec = importlib.util.spec_from_file_location('h3_maplib', _p)
maplib = sys.modules.get('h3_maplib') or importlib.util.module_from_spec(_spec)
if 'h3_maplib' not in sys.modules:
    sys.modules['h3_maplib'] = maplib
    _spec.loader.exec_module(maplib)

INDEX_BITS = 17                 # ODST stringid index bits (maplib.stringid docstring)
SCNR_MAPTYPE, SCNR_SUBTYPE = 0x0, 0x1
SQUAD_GROUPS, SQUADS, ZONES, SCRIPTS, TITLES, EXPRS, STRINGS = 0x3AC, 0x3B8, 0x3C4, 0x42C, 0x480, 0x4DC, 0x418
MAP_TYPES = {0: 'solo', 1: 'multiplayer', 2: 'main_menu'}
SUB_TYPES = {0: 'none', 1: 'hub', 2: 'level', 3: 'scene', 4: 'cinematic'}
FN_NODE_VT, FN_NODE_FLAGS = 2, 9
COMMON_SEGMENTS = {'questionaire', 'mission_start'}   # present in every map's shared startup code
HUB = 'h100'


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
    raw = (pathlib.Path(mcc) / 'data' / 'BuiltInData' / 'Halo3ODST.json').read_bytes().decode('utf-8-sig')
    return json.loads(strip_line_comments(raw))['CampaignMaps']


def display_name(map_id):
    pre = '_map_id_halo3odst_'
    if not map_id.startswith(pre):
        raise ValueError(map_id)
    name = map_id[len(pre):].replace('_', ' ').title()
    return name.replace('Oni ', 'ONI ').replace('Nmpd Hq', 'NMPD HQ').replace(' To ', ' to ')


class Scenario:
    def __init__(self, path):
        self.m = m = maplib.H3Map(path, index_bits=INDEX_BITS)
        self.sc = m.scnr()
        o = self.sc['off']
        self.map_type, self.sub_type = m.m[o + SCNR_MAPTYPE], m.m[o + SCNR_SUBTYPE]
        size, _, _, p, _ = struct.unpack_from('<5I', m.m, o + STRINGS)
        self.str_size, self.str_base = size, m.v2f(p << 2)
        n, self.eo = m.block(self.sc, EXPRS)
        self.nodes = [struct.unpack_from('<HHhhIIIH', m.m, self.eo + 24 * i) for i in range(n)]
        c, a = m.block(self.sc, SCRIPTS)
        self.scripts = [(m.m[a + 0x34 * i:a + 0x34 * i + 32].split(b'\0')[0].decode('latin1'),
                         struct.unpack_from('<H', m.m, a + 0x34 * i + 32)[0]) for i in range(c)]

    def sstr(self, off):
        return self.m.cstr(self.str_base + off) if off < self.str_size else None

    def locale_en(self):
        """{raw stringid: English text}. matg + 24 + 80*lang = {count, size, index offset, strings offset} (section-3
        addresses); entries are {stringid, offset}. R/Common/Gen3/LocaleIndex.cs:35-105."""
        m = self.m
        (g,) = m.find('matg')
        cnt, _size, io, so = struct.unpack_from('<4i', m.m, g['off'] + 24)
        ib, sb = m.s2f(3, io), m.s2f(3, so)
        out = {}
        for i in range(cnt):
            sid, off = struct.unpack_from('<Ii', m.m, ib + 8 * i)
            if off >= 0:
                out.setdefault(sid, m.cstr(sb + off, 4096))
        return out

    def calls(self, fname):
        """[(node index, line, [(value type, raw value, string or None)])] for every call of `fname`."""
        out = []
        for i, (_s, _op, vt, fl, nxt, sa, _val, ln) in enumerate(self.nodes):
            if vt == FN_NODE_VT and (fl & 0x1F) == FN_NODE_FLAGS and sa < self.str_size and self.sstr(sa) == fname:
                args, k = [], 0
                while nxt != 0xFFFFFFFF and (nxt & 0xFFFF) != 0xFFFF and k < 24:
                    a = self.nodes[nxt & 0xFFFF]
                    s = self.sstr(a[5]) if (a[3] & 1) and a[2] in (9, 11, 10) and a[5] < self.str_size else None
                    args.append((a[2], a[6], s))
                    nxt, k = a[4], k + 1
                out.append((i, ln, args))
        return out

    def squad_stats(self):
        m = self.m
        sg, _ = m.block(self.sc, SQUAD_GROUPS)
        sq, _ = m.block(self.sc, SQUADS)
        z, _ = m.block(self.sc, ZONES)
        return sg, sq, z


def build(mcc):
    mcc = pathlib.Path(mcc)
    out = []
    for n, e in enumerate(campaign(mcc), 1):
        code = e['LegacyMapName'].lower()
        sc = Scenario(mcc / 'halo3odst' / 'maps' / f'{e["LegacyMapName"]}.map')
        loc = sc.locale_en()
        sid_titles = []
        c, a = sc.m.block(sc.sc, TITLES)
        for i in range(c):
            sid = struct.unpack_from('<I', sc.m.m, a + 0x28 * i)[0]
            sid_titles.append({'i': i, 'text': loc.get(sid)})
        used = sorted({struct.unpack('<I', struct.pack('<I', args[0][1] & 0xFFFFFFFF))[0] & 0xFFFF
                       for _i, _l, args in sc.calls('cinematic_set_title') if args})
        segs, seen = [], set()
        for _i, _l, args in sc.calls('data_mine_set_mission_segment'):
            s = args[0][2] if args else None
            if s and s not in COMMON_SEGMENTS and s not in seen:
                seen.add(s); segs.append(s)
        beacons = [args[0][2] for _i, _l, args in sc.calls('gp_notify_beacon_found') if args]
        advance = [args[0][2] for fn in ('game_level_advance', 'prepare_game_level', 'game_level_prepare')
                   for _i, _l, args in sc.calls(fn) if args and args[0][2] and args[0][2] != 'scene_name']
        arg_logs = sorted({re.sub(r'_(tap|hold)$', '', s) for s, _t in sc.scripts if s.startswith('arg_')})
        sg, sq, z = sc.squad_stats()
        out.append({
            'n': n, 'code': code, 'map_id': e['BuiltInMapId'], 'legacy_id': e['LegacyMapId'],
            'name': display_name(e['BuiltInMapId']), 'scenario': sc.m.scenario_path,
            'map_type': MAP_TYPES.get(sc.map_type, sc.map_type), 'sub_type': SUB_TYPES.get(sc.sub_type, sc.sub_type),
            'game_won_calls': len(sc.calls('game_won')), 'game_lost_calls': len(sc.calls('game_lost')),
            'next_level_args': advance, 'beacons_found': beacons,
            'audio_log_scripts': arg_logs, 'mission_segments': segs,
            'titles': sid_titles, 'titles_set_by_script': used,
            'counts': {'squad_groups': sg, 'squads': sq, 'zones': z, 'scripts': len(sc.scripts),
                       'tags': sc.m.tag_count},
            'build': sc.m.build,
        })
        sc.m.close()
    return {'engine': 'Halo3ODST', 'hub': HUB, 'missions': out}


def main(argv):
    check = '--check' in argv
    args = [a for a in argv if a != '--check']
    if len(args) != 2:
        raise SystemExit(__doc__)
    text = (json.dumps(build(args[0]), indent=1, ensure_ascii=False) + '\n').encode('utf-8')
    out = pathlib.Path(args[1])
    if check:
        if not out.exists() or out.read_bytes() != text:
            print(f'DRIFT: {out} is stale'); return 1
        print(f'ok: {out.name} up to date'); return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(text)
    print(f'wrote {out}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
