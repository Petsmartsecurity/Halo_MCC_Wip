"""Generate the apworld's Halo: Reach mission and chapter data from data/reach/missions.json (ADR-007, step 8.REACH.A).
Usage: python -I gen_apworld_missions.py <missions.json> <haloreach_location_data.py> [--check]
IDs (ADR-007 decision 1): B = 600000 + 1000*n is the Access item and the Complete location of mission n (n = MCC order 1..12); chapter k of
a mission is B + 10 + k (k from the frozen K_ORDER of tools/reach/build_missions.py). Only the nine story missions with `pool: true` are
generated (QUESTIONS #22 A): Noble Actual and Credits are cutscene-class, Lone Wolf is always open with no checks, so none of them has ids.
Reach has no skull, kill or effect ids in this step (QUESTIONS #23/#28 come later). --check exits 1 if the committed output differs
(gate 'reach-missions'). The logic is tools/shared/apworld_missions_gen.py."""
import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'shared'))
import apworld_missions_gen as shared

SPEC = shared.GameSpec('reach/gen_apworld_missions.py', 'REACH', 600000)

REACH_OFFSET = SPEC.offset


def build(doc):
    return shared.build(SPEC, doc)


def render(doc):
    missions, chapters = build(doc)
    return shared.render(SPEC, missions, chapters)


if __name__ == '__main__':
    sys.exit(shared.main(SPEC, sys.argv[1:]))
