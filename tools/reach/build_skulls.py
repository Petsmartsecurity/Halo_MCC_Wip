"""Halo: Reach skull table (PLAN 8.REACH.SK3, docs/research/reach-skulls.md sections 1.1, 3, 3b): the 14 pool skulls -> data/reach/skulls.json.
Usage: python -I build_skulls.py <skulls.json> [--check]
The table below is FROZEN input (hand-written from the research doc, QA 8.REACH.SK0). Released IDs only grow (tests/test_reach_skulls.py pins a literal
id -> name table and, when the MCC install is present, the careerdb `<HaloReach><Skulls>` order).
- index i = careerdb menu order 1..14 (Boots Off The Ground, 15th in careerdb, is never an item, never forced, never a check: QUESTIONS #28 b).
- MCC bit = the shared alphabetical MCC bit table (h2-skulls.md 4.2); item id = 96000 + MCC bit (game digit 6; items below 100000 never collide with a location).
- engine id = the engine's skull id (`skull_apply` assigns `G+0x1EAC8` from `options+0x1D8`, bit = engine id). H until the observe session settles R1/R2
  (reach-skulls.md section 6): bits 8 (Cowbell), 19 (IWHBYD), 35 (Tilt) and engine ids 11, 13, 7 are H, Bandanna 18 is V (CE const 0x4 is bit 2 in MCC order).
- run-check location id = 600100 + i (QUESTIONS #30: any_mission, 14 locations). The per-mission modes would use B + 100 + i later (append-only).
--check exits 1 if the committed output differs (gate 'reach-skulls')."""
import json, pathlib, sys

ITEM_BASE = 96000
RUN_BASE = 600100

# index i, name (the apworld's: "Bandana"), MCC bit, engine id, scoring (careerdb multiplier > 1.0)
TABLE = [
    (1, 'Bandana', 2, 18, False), (2, 'Black Eye', 3, 1, True), (3, 'Blind', 4, 10, True), (4, 'Catch', 7, 3, True),
    (5, 'Cowbell', 8, 11, False), (6, 'Famine', 11, 5, True), (7, 'Fog', 13, 4, True), (8, 'Grunt Birthday Party', 16, 12, False),
    (9, 'Iron', 18, 0, True), (10, 'IWHBYD', 19, 13, False), (11, 'Mythic', 23, 8, True), (12, 'Thunderstorm', 34, 6, True),
    (13, 'Tilt', 35, 7, True), (14, 'Tough Luck', 36, 2, True),
]


def build():
    if [r[0] for r in TABLE] != list(range(1, 15)):
        raise SystemExit('indices must be 1..14 in order')
    for col in (1, 2, 3):
        if len({r[col] for r in TABLE}) != 14:
            raise SystemExit(f'column {col} must be unique')
    skulls = [{'i': i, 'name': n, 'bit': b, 'engine': e, 'scoring': s, 'item': f'{n} Skull (Halo Reach)', 'item_id': ITEM_BASE + b,
               'run_location': f'Skull Run - {n} (Halo Reach)', 'run_id': RUN_BASE + i} for i, n, b, e, s in TABLE]
    return {'rule': 'item = 96000 + MCC bit; run-check location = 600100 + i (i = careerdb order 1..14); engine id = H until the observe session',
            'item_base': ITEM_BASE, 'run_base': RUN_BASE, 'skulls': skulls}


def render(doc):
    return (json.dumps(doc, indent=1, ensure_ascii=True) + '\n').encode('utf-8')


def main(argv):
    check = '--check' in argv
    args = [a for a in argv if a != '--check']
    if len(args) != 1:
        raise SystemExit(__doc__)
    out = pathlib.Path(args[0])
    text = render(build())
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
