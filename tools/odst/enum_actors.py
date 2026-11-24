"""Halo 3: ODST AI enumeration (step 8.ODST.0 data pass) -> data/odst/actors.json. Read-only on the MCC install.
Usage: python -I enum_actors.py <MCC dir> <out.json> [--check]

Layouts (upstream/Assembly/src/Assembly/Plugins/ODSTMCC, cited, nothing copied):
  scnr.xml:3712 Squad Groups +0x3AC (0x28 B: name[32], parent i16 @+0x20), :3719 Squads +0x3B8 (0x6C B: name[32],
  flags u32 @+0x20, team i16 @+0x24 (enum :3741-3757), parent group i16 @+0x26, initial zone i16 @+0x28,
  Spawn Formations block @+0x30 (0x6C B, difficulty flags u16 @+0), Single Locations @+0x3C (0x90 B, difficulty u16 @+0,
  character type i16 @+0x32), Designer Cells @+0x54 (0x84 B: difficulty u16 @+4, normal count i16 @+0x10, Character
  Type block @+0x14 (0x10 B: character index i16 @+0xC))), :4476 Character Palette +0x3E8 (tagref array, 0x10 B).
  char.xml:12 Unit tagRef @+0x14 (id @+0x20); bipd.xml:393 / vehi.xml:390 Default Team i16 @+0x10C.
Class: squad team if not Default, else the character's unit default team: Covenant/Flood/Sentinel/Heretic/Prophet/Guilty
= hostile (as far as the tag says; ODST has no Flood), Player/Human = friendly, anything unresolved = unknown.
UNVERIFIED (U): difficulty semantics (flags 0 = all difficulties), whether every cell actually spawns, and whether
"Initially Placed" is the only way a squad gets placed (scripts ai_place many); this is placement data, not reachability.
"""
import importlib.util, json, pathlib, struct, sys

_here = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location('odst_build_missions', _here / 'build_missions.py')
bm = sys.modules.get('odst_build_missions') or importlib.util.module_from_spec(_spec)
if 'odst_build_missions' not in sys.modules:
    sys.modules['odst_build_missions'] = bm
    _spec.loader.exec_module(bm)

TEAMS = {0: 'default', 1: 'player', 2: 'human', 3: 'covenant', 4: 'flood', 5: 'sentinel', 6: 'heretic', 7: 'prophet',
         8: 'guilty'}
HOSTILE = {'covenant', 'flood', 'sentinel', 'heretic', 'prophet', 'guilty'}
FRIENDLY = {'player', 'human'}
DIFFS = ('easy', 'normal', 'heroic', 'legendary')
CHAR_UNIT, UNIT_TEAM = 0x20, 0x10C        # char tagRef id at +0x14+0xC; Default Team
PALETTE = 0x3E8


def klass(team):
    return 'hostile' if team in HOSTILE else 'friendly' if team in FRIENDLY else 'unknown'


def on(flags, d):
    """Difficulty d (0-3) is active: flags 0 means all (U)."""
    return flags == 0 or bool(flags & (1 << d))


def enum_map(path):
    sc = bm.Scenario(path)
    m = sc.m
    mm = m.m
    pal = []
    c, a = m.block(sc.sc, PALETTE)
    for i in range(c):
        t = m.tag_by_id(struct.unpack_from('<I', mm, a + 16 * i + 12)[0])
        unit = team = None
        if t:
            uid = struct.unpack_from('<I', mm, t['off'] + CHAR_UNIT)[0]
            ut = m.tag_by_id(uid)
            if ut:
                unit = ut['name']
                team = TEAMS.get(struct.unpack_from('<h', mm, ut['off'] + UNIT_TEAM)[0], 'other')
        pal.append({'character': t['name'] if t else None, 'unit': unit, 'unit_team': team})
    groups = []
    c, a = m.block(sc.sc, bm.SQUAD_GROUPS)
    for i in range(c):
        e = a + 0x28 * i
        groups.append({'name': mm[e:e + 32].split(b'\0')[0].decode('latin1'), 'parent': struct.unpack_from('<h', mm, e + 0x20)[0]})
    squads = []
    c, a = m.block(sc.sc, bm.SQUADS)
    for i in range(c):
        e = a + 0x6C * i
        name = mm[e:e + 32].split(b'\0')[0].decode('latin1')
        flags, team, grp, zone = struct.unpack_from('<IhhH', mm, e + 0x20)
        team = TEAMS.get(team, 'other')
        n_sf, _ = m.block_at(e + 0x30)
        n_sl, sla = m.block_at(e + 0x3C)
        n_dc, dca = m.block_at(e + 0x54)
        counts = [0, 0, 0, 0]
        chars = []
        for j in range(n_dc):
            d = dca + 0x84 * j
            diff, = struct.unpack_from('<H', mm, d + 4)
            nrm, = struct.unpack_from('<h', mm, d + 0x10)
            nct, cta = m.block_at(d + 0x14)
            names = []
            for k in range(nct):
                ci, = struct.unpack_from('<h', mm, cta + 16 * k + 12)
                if 0 <= ci < len(pal):
                    names.append(ci)
            for dd in range(4):
                if on(diff, dd):
                    counts[dd] += max(nrm, 0)
            chars += names
        for j in range(n_sl):
            d = sla + 0x90 * j
            diff, = struct.unpack_from('<H', mm, d)
            ci, = struct.unpack_from('<h', mm, d + 0x32)
            if 0 <= ci < len(pal):
                chars.append(ci)
            for dd in range(4):
                if on(diff, dd):
                    counts[dd] += 1
        chars = sorted(set(chars))
        eff = team
        if team == 'default':
            ts = {pal[ci]['unit_team'] for ci in chars}
            eff = ts.pop() if len(ts) == 1 else ('mixed' if ts else 'unresolved')
        cls = klass(eff) if eff not in ('mixed', 'unresolved') else (
            'hostile' if {pal[ci]['unit_team'] for ci in chars} <= HOSTILE else 'unknown')
        squads.append({'i': i, 'name': name, 'group': grp, 'zone': zone, 'initially_placed': bool(flags & 0x10),
                       'team': team, 'effective_team': eff, 'class': cls, 'characters': chars,
                       'cells': n_dc, 'singles': n_sl, 'formations': n_sf,
                       'actors': dict(zip(DIFFS, counts))})
    out = {'palette': pal, 'squad_groups': groups, 'squads': squads}
    sc.m.close()
    return out


def build(mcc):
    mcc = pathlib.Path(mcc)
    res = {'engine': 'Halo3ODST', 'missions': {}}
    for e in bm.campaign(mcc):
        code = e['LegacyMapName'].lower()
        d = enum_map(mcc / 'halo3odst' / 'maps' / f'{e["LegacyMapName"]}.map')
        tot = {'hostile': 0, 'friendly': 0, 'unknown': 0}
        for s in d['squads']:
            tot[s['class']] += s['actors']['normal']
        d['summary_normal'] = {**tot, 'squads': len(d['squads']),
                               'initially_placed': sum(s['initially_placed'] for s in d['squads'])}
        res['missions'][code] = d
    return res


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
