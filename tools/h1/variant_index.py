"""Map each mission's actor_variant tag index -> species, for telemetry (the DLL logs the variant tag handle's
index). Usage: python -I variant_index.py <maps_dir> <out variants.json> [<out variant_teams.json>]
variant_teams.json (ADR-003 amendment 2): {mission: {tag_index: [actv tag name, default team]}}, the same actv -> unit ->
default-team resolution that produces actors.json `actor_teams` (enum_actors.variant_teams). The generators derive the
launcher's hostile countable variant sets from it (gen_launcher_kills.py), so no map is needed at build time."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from maplib import H1Map
from build_catalog import CAMPAIGN, species
from enum_actors import variant_teams

def variants(path):
    m = H1Map(path)
    return {str(i): species(t['name']) for i, t in enumerate(m.tags) if t['cls'] == 'actv'}

if __name__ == '__main__':
    root = pathlib.Path(sys.argv[1])
    out = {c: variants(root / f'{c}.map') for c in CAMPAIGN}
    pathlib.Path(sys.argv[2]).write_bytes((json.dumps(out, indent=1, sort_keys=True) + '\n').encode('utf-8'))
    if len(sys.argv) > 3:
        teams = {c: {str(i): list(v) for i, v in variant_teams(H1Map(root / f'{c}.map')).items()} for c in CAMPAIGN}
        pathlib.Path(sys.argv[3]).write_bytes((json.dumps(teams, indent=1, sort_keys=True) + '\n').encode('utf-8'))
    print({c: len(v) for c, v in out.items()})
