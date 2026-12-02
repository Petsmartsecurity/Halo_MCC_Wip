"""Generate the apworld's Halo 3 mission/chapter data from data/halo3/missions.json (ADR-007, 8.H3.B1).
Usage: python -I gen_apworld_missions.py <missions.json> <halo3_location_data.py> [--check]
IDs (ADR-007 decision 1): B = 300000 + 1000*n is the Access item and the Complete location; B+10+k is chapter k.
Arrival and Epilogue (cutscene-class) are not generated. --check exits 1 if the committed output differs (gate 'h3-missions').
The logic lives in tools/shared/apworld_missions_gen.py (shared with Halo 2); this is the Halo 3 spec."""
import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'shared'))
import apworld_missions_gen as shared

SPEC = shared.GameSpec('h3/gen_apworld_missions.py', 'H3', 300000)

H3_OFFSET = SPEC.offset


def build(doc):
    return shared.build(SPEC, doc)


def render(missions, chapters):
    return shared.render(SPEC, missions, chapters)


if __name__ == '__main__':
    sys.exit(shared.main(SPEC, sys.argv[1:]))
