"""Generate the apworld's Halo 3: ODST mission and hub-check data from data/odst/missions.json (ADR-007, step 8.ODST.A).
Usage: python -I gen_apworld_missions.py <missions.json> <halo_odst_location_data.py> [--check]
IDs (ADR-007 decision 1): B = 500000 + 1000*n is the Access item and the Complete location of mission n (n = MCC order 1..11; Prepare to Drop
n=1 and Epilogue n=11 are cutscene-class: no ids). ODST-only types live in blocks 80..89 of a mission's id space:
  beacon k (k = 1..6, hub order of `beacons_found`)            hub B + 800 + k             (type 80)
  audio log j of hub scene i (i = 1.. in order of appearance)  hub B + 800 + 10*i + j      (types 81..85; 29 logs)
  audio log j of any other mission (Data Hive)                  B + 810 + j                 (type 81)
The hub (Mombasa Streets) has an Access item but NO Complete location (QUESTIONS #19 = C, 2026-12-02): its id B stays a reserved gap in the
location space, listed in NO_COMPLETE so the apworld skips it. Pool of Complete locations = 8.
Mission segments (the chapter analogue) are NOT generated: no checks yet (docs/QUESTIONS.md #20), ODST_CHAPTERS is empty.
--check exits 1 if the committed output differs (gate 'odst-missions'). The logic is tools/shared/apworld_missions_gen.py."""
import pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'shared'))
import apworld_missions_gen as shared


def extras(doc, missions):
    by_code = {m['code']: m for m in doc['missions']}
    name = lambda code: by_code[code]['name']
    hub = by_code[doc['hub']]
    hub_base = missions[hub['name']][2]
    beacons = {}
    for k, code in enumerate(hub['beacons_found'], 1):
        beacons[f"{hub['name']} - Beacon ({name(code)})"] = (hub['name'], hub_base + 800 + k)
    logs = {}
    for m in doc['missions']:
        if not m.get('audio_log_scripts'):
            continue
        base = missions[m['name']][2]
        scenes = []                                             # scene code in order of appearance
        for s in m['audio_log_scripts']:
            mt = re.fullmatch(r'arg_(\w+?)_(\d+)', s)
            if not mt:
                raise SystemExit(f'bad audio log script name: {s}')
            scene, j = mt.group(1), int(mt.group(2))
            if scene not in scenes:
                scenes.append(scene)
            if m['code'] == doc['hub']:
                loc = f"{m['name']} - Audio Log ({name(scene)} {j})"
                logs[loc] = (m['name'], base + 800 + 10 * (scenes.index(scene) + 1) + j)
            else:
                logs[f"{m['name']} - Audio Log {j}"] = (m['name'], base + 810 + j)
    ids = [v[1] for v in (*beacons.values(), *logs.values())]
    if len(set(ids)) != len(ids):
        raise SystemExit('ODST extra location ids collide')
    no_complete = {hub['name']: (hub['name'], hub_base)}        # QUESTIONS #19 = C: the hub's Complete location is not generated
    return [('BEACONS', beacons), ('AUDIO_LOGS', logs), ('NO_COMPLETE', no_complete)]


SPEC = shared.GameSpec('odst/gen_apworld_missions.py', 'ODST', 500000, extras)

ODST_OFFSET = SPEC.offset


def build(doc):
    return shared.build(SPEC, doc)


def render(doc):
    missions, chapters = build(doc)
    return shared.render(SPEC, missions, chapters, extras(doc, missions))


if __name__ == '__main__':
    sys.exit(shared.main(SPEC, sys.argv[1:]))
