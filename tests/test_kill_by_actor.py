"""ADR-003 amendment 2: kills are counted by actor variant, not by squad. Replays the real Phase 4 telemetry logs
through reachability.fold (the same rule as the launcher's KillTracker) and checks the encounter-team assumption."""
import json, pathlib, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'h1'))
import reachability as r
import build_catalog as bc

TEAM_INDEX = ['default by unit', 'player', 'human', 'covenant', 'flood', 'sentinel', 'unused6', 'unused7', 'unused8', 'unused9']


def load(rel):
    return json.loads((ROOT / rel).read_text(encoding='utf-8'))


class ReplayCounts(unittest.TestCase):
    def test_telemetry_replay_counted_kills(self):
        teams = load('data/h1/variant_teams.json')
        hv = {m: bc.hostile_variants(t) for m, t in teams.items()}
        # the Phase 4 Normal logs only (pinned numbers); later Legendary logs (2026-11-28) are checked in test_difficulty
        normal = (e for e in r.load_events(ROOT / 'data/h1/telemetry') if e['_file'] < 'haloap_telemetry_20261128')
        _, kills = r.fold(normal, load('data/h1/kill_catalog.json'),
                          load('data/h1/variants.json'), hv)
        counted = {m: k['counted'] for m, k in kills.items()}
        # Run 2 (haloap_telemetry_20261121-223644): a30 / b30 match the orchestrator's analysis exactly.
        self.assertEqual(counted['a30'], 166)
        self.assertEqual(counted['b30'], 144)
        # a50 305 (orchestrator estimated 306) and a10 133 (estimated 137): every other event in those logs is a
        # human-team variant (crewman / marine / captain_ingame), which the rule excludes by design.
        self.assertEqual(counted['a50'], 305)
        self.assertEqual(counted['a10'], 133)
        # Run 3 (haloap_telemetry_20261123-173143): b40 finished (279 from run 2's partial play + this run) and c10.
        # c10 counts no infection forms: swarm deaths never reach actor_died (they are logged as SWARM since PLAN 5.7).
        self.assertEqual(counted['b40'], 663)
        self.assertEqual(counted['c10'], 169)
        # Run 4 (haloap_telemetry_20261123-215643): c20 The Library, one run with a skip and a death revert. 484 counted
        # against a map Normal count of 322: respawning encounters spawn more than the starting locations hold.
        self.assertEqual(counted['c20'], 484)
        # before the fix (squad-gated) a30 counted only 87 and a50 209: migration destinations were dropped
        self.assertEqual(kills['a30']['unique'], 87)
        self.assertEqual(kills['a50']['unique'], 209)

    def test_every_non_counted_replayed_actor_is_friendly(self):
        """Nothing hostile is silently dropped: any death/erase whose variant is not counted has a non-hostile team."""
        teams = load('data/h1/variant_teams.json')
        hv = {m: set(bc.hostile_variants(t)) for m, t in teams.items()}
        for e in r.load_events(ROOT / 'data/h1/telemetry'):
            if e.get('ev') in ('death', 'erase') and e['variant'] not in hv[e['mission']]:
                # an unknown variant would be dropped silently (e.g. a map patch renumbered tags): fail on it
                t = teams[e['mission']].get(str(e['variant']))
                self.assertIsNotNone(t, ('variant missing from map data', e))
                self.assertTrue(t[1] not in bc.HOSTILE or bc.species(t[0]) in bc.UNCOUNTABLE, e)


class EncounterTeamOverride(unittest.TestCase):
    def test_no_encounter_flips_hostility(self):
        """A CE encounter can set a non-default team. The rule uses the actor's default team, which is only valid
        if no encounter makes a hostile actor friendly or the reverse. Asserted over every encounter in every mission."""
        actors = load('data/h1/actors.json')
        overrides = []
        for m, mi in actors.items():
            for ei, enc in enumerate(mi['encounters']):
                if enc['team'] == 0:
                    continue
                eff = TEAM_INDEX[enc['team']]
                for s in enc['squads']:
                    for a in bc.effective_actors(s):
                        default = mi['actor_teams'].get(a)
                        overrides.append((m, ei, a, default, eff))
                        self.assertEqual(default in bc.HOSTILE, eff in bc.HOSTILE, (m, ei, a, default, eff))
        # the only override in the game (d20 enc 49 'enc7_0': covenant + flood actors set to team flood) is hostile -> hostile
        self.assertTrue(overrides and all(o[0] == 'd20' and o[1] == 49 for o in overrides), overrides)


if __name__ == '__main__':
    unittest.main()
