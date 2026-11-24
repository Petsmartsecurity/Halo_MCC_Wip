"""Halo 2 skull table (PLAN 8.H2.9b): the 15 hidden skulls and the 35 engine skulls -> data/halo2/skulls.json.
Usage: python -I build_skulls.py <missions.json> <skulls.json> [--check]
The table below is FROZEN input (hand-written from docs/research/h2-skulls.md section 1, 5.1 and Appendix A; every row was
verified there against the 15 campaign maps and halo2.dll). Released IDs only grow: tests/test_h2_skulls.py pins a literal id ->
name table and, when the MCC install is present, re-counts the `ball\\head_sp` / `ball\\head` placements of every map.
IDs (ADR-004 scheme, B = 200000 + 1000*n of the mission): location = B + 21 (+ 22 for a second skull in the same mission, in
engine id order); item = 92000 + MCC skull bit (the bit is the host skull id, so the DLL needs no index table).
Item names are "<Skull> Skull (Halo 2)". --check exits 1 if the committed output differs (gate 'h2-skulls')."""
import json, pathlib, sys

H2_OFFSET = 200000
SKULL_LOC_OFFSET = 21        # B + 21 .. (CE uses 20 + index; H2 chapters use B+11..B+19, completes B)
BS = chr(92)                 # backslash (tag names use it)
ITEM_BASE = 92000           # + MCC bit index 0..37; CE disablers use 90001..90023 (apworld items.py)

# engine id n -> (MCC bit, name): Appendix A of docs/research/h2-skulls.md (decompile of 0x38a00 + 0x6bd860)
CATALOG = [
    (0, 9, 'Envy'), (1, 16, 'Grunt Birthday Party'), (2, 1, 'Assassins'), (3, 34, 'Thunderstorm'), (4, 11, 'Famine'),
    (5, 19, 'IWHBYD'), (6, 4, 'Blind'), (7, 15, 'Ghost'), (8, 3, 'Black Eye'), (9, 7, 'Catch'), (10, 29, 'Sputnik'),
    (11, 18, 'Iron'), (12, 23, 'Mythic'), (13, 0, 'Anger'), (14, 32, "That's Just... Wrong"), (15, 2, 'Bandana'),
    (16, 6, 'Boom'), (17, 10, 'Eye Patch'), (18, 13, 'Fog'), (19, 14, 'Foreign'), (20, 17, 'Grunt Funeral'),
    (21, 24, 'Pinata'), (22, 26, 'Recession'), (23, 21, 'Malfunction'), (24, 30, 'Streaking'), (25, 20, 'Jacked'),
    (26, 27, 'Scarab'), (27, 31, 'Swarm'), (28, 12, 'Feather'), (29, 5, 'Bonded Pair'), (30, 22, 'Masterblaster'),
    (31, 28, 'SO...ANGRY...'), (32, 25, 'Prophet Birthday Party'), (33, 33, 'They Come Back'), (34, 37, 'Acrophobia'),
]
# hidden skulls: engine id -> (mission n in MCC order, map code, Legendary-only). Section 1 of the research doc.
HIDDEN = {
    0: (8, '05a_deltaapproach', False), 1: (6, '04a_gasgiant', False), 2: (9, '05b_deltatowers', False),
    3: (3, '01b_spacestation', True), 4: (7, '04b_floodlab', False), 5: (4, '03a_oldmombasa', True),
    6: (4, '03a_oldmombasa', False), 7: (13, '08a_deltacliffs', True), 8: (15, '08b_deltacontrol', True),
    9: (5, '03b_newmombasa', True), 10: (11, '06b_floodzone', False), 11: (14, '07b_forerunnership', True),
    12: (10, '06a_sentinelwalls', False), 13: (12, '07a_highcharity', False), 14: (2, '01a_tutorial', True),
}


def build(missions_doc):
    by_n = {m['n']: m for m in missions_doc['missions'] if not m['cutscene']}
    names = dict((n, (bit, name)) for n, bit, name in CATALOG)
    if len(names) != 35 or len({b for b, _ in names.values()}) != 35 or len({nm for _, nm in names.values()}) != 35:
        raise SystemExit('catalog: engine ids, bits and names must each be unique (35)')
    if sorted(HIDDEN) != list(range(15)):
        raise SystemExit('hidden skulls must be engine ids 0..14 exactly once')
    nth = {}
    hidden = []
    for n in sorted(HIDDEN, key=lambda k: (HIDDEN[k][0], k)):
        mn, code, legendary = HIDDEN[n]
        m = by_n.get(mn)
        if not m or m['code'] != code:
            raise SystemExit(f'skull {n}: mission {mn} / {code} disagrees with missions.json')
        nth[mn] = nth.get(mn, 0) + 1
        bit, name = names[n]
        hidden.append({'n': n, 'name': name, 'bit': bit, 'mission': m['name'], 'mission_n': mn, 'code': code,
                       'legendary_only': legendary, 'location': f'{m["name"]} - {name} Skull',
                       'location_id': H2_OFFSET + 1000 * mn + SKULL_LOC_OFFSET + nth[mn] - 1,
                       'item': f'{name} Skull (Halo 2)', 'item_id': ITEM_BASE + bit})
    catalog = [{'n': n, 'name': name, 'bit': bit, 'item': f'{name} Skull (Halo 2)', 'item_id': ITEM_BASE + bit,
                'hidden': n in HIDDEN} for n, bit, name in CATALOG]
    return {'rule': 'location = 200000 + 1000*mission_n + 21 (+1 for the second skull of a mission); item = 92000 + MCC bit',
            'hidden': hidden, 'catalog': catalog}


def placements(map_path):
    """Names of the scenario weapon placements whose palette tag is a skull weapon (ball/head_sp or ball/head) in one campaign map:
    the independent re-count of the hidden skulls (docs/research/h2-skulls.md section 1). Read-only (maplib opens `rb`)."""
    import importlib.util, struct
    here = pathlib.Path(__file__).parent
    spec = importlib.util.spec_from_file_location('h2_maplib_skulls', here / 'maplib.py')
    maplib = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(maplib)
    mp = maplib.H2Map(map_path)
    scnr = mp.scnr()
    by_id = {t['id']: t['name'] for t in mp.tags}
    palette = [by_id.get(struct.unpack_from('<II', e, 0)[1], '') for e in mp.elements(scnr, 0x98, 0x28)]
    out = []
    for e in mp.elements(scnr, 0x90, 0x54):
        idx = struct.unpack_from('<h', e, 0)[0]
        if 0 <= idx < len(palette) and palette[idx].replace('/', BS).endswith((BS + 'ball' + BS + 'head_sp', BS + 'ball' + BS + 'head')):
            out.append(palette[idx])
    return out


def render(doc):
    return (json.dumps(doc, indent=1, ensure_ascii=True) + '\n').encode('utf-8')


def main(argv):
    check = '--check' in argv
    args = [a for a in argv if a != '--check']
    if len(args) != 2:
        raise SystemExit(__doc__)
    src, out = pathlib.Path(args[0]), pathlib.Path(args[1])
    text = render(build(json.loads(src.read_text(encoding='utf-8'))))
    if check:
        if not out.exists() or out.read_bytes() != text:
            print(f'DRIFT: {out} is stale; run build_skulls.py without --check')
            return 1
        print(f'ok: {out.name} up to date')
        return 0
    out.write_bytes(text)
    print(f'wrote {out}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
