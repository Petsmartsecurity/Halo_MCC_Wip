"""Generate the apworld's Halo 2 mission/chapter data from data/halo2/missions.json (ADR-004, 8.H2.6b).
Usage: python -I gen_apworld_missions.py <missions.json> <halo2_location_data.py> [--check]
IDs (ADR-004 decision 1): B = 200000 + 1000*n is the Access item and the Complete location; B+10+k is chapter k.
The Heretic (cutscene) is not generated. --check exits 1 if the committed output differs (gate 'h2-missions').
The logic lives in tools/shared/apworld_missions_gen.py (shared with Halo 3, ADR-007); this is the Halo 2 spec."""
import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'shared'))
import apworld_missions_gen as shared

SPEC = shared.GameSpec('h2/gen_apworld_missions.py', 'H2', 200000)

H2_OFFSET = SPEC.offset


def build(doc):
    return shared.build(SPEC, doc)


def render(missions, chapters):
    return shared.render(SPEC, missions, chapters)


if __name__ == '__main__':
    sys.exit(shared.main(SPEC, sys.argv[1:]))
