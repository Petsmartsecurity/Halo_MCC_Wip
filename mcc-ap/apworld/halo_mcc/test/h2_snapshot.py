"""Golden cases for Halo 2 seeds (QA 8.H3.B0 M1): H2-only and CE+H2, captured from the code BEFORE Halo 3 support so the
registry refactor of step 8.H3.B1 can be proven not to reorder the pool, locations, logic, RNG or fill of a seed that does
not use Halo 3. Same snapshot as ce_snapshot (it includes the whole slot_data), different option combinations.
    cd .toolchain/ap-run; python -m worlds.halo_mcc.test.h2_snapshot <source note> <h2_golden.json>
(Only re-capture after an Archipelago upgrade, or with code whose H2 output is already known to be right.)"""
from .ce_snapshot import golden_json, snapshot, MCCWorld

H2_ONLY = {"ce_enabled": False, "h2_enabled": True}
BOTH = {"ce_enabled": True, "h2_enabled": True}
SEEDS = [1, 2, 3, 4, 5, 123456]


def _matrix():
    cases = []
    for gname, games in (("h2", H2_ONLY), ("ce_h2", BOTH)):
        for goal in ("per_game", "one_final"):
            for finals in ("fixed", "random"):
                for skulls in (0, 2):
                    opts = {**games, "goal_mode": goal, "h2_skullsanity": skulls}
                    if finals == "random":
                        opts["h2_final_mission"] = "random_choice"
                        if games is BOTH:
                            opts["ce_final_mission"] = "random_choice"
                    cases.append((f"{gname}/{goal}/{finals}/skulls{skulls}", opts))
    return cases


CASES = _matrix() + [
    ("h2/legendary_skulls_req3", {**H2_ONLY, "h2_skullsanity": "all", "h2_legendary_skulls": True, "h2_skulls_required": 3}),
    ("h2/kills_effects", {**H2_ONLY, "effect_items": True, "kill_milestone_interval": 25}),
    ("ce_h2/skulls_all_kills", {**BOTH, "skullsanity": "all", "h2_skullsanity": "all", "kill_milestone_interval": 25,
                                 "kill_species_checks": True}),
    ("ce_h2/effects_one_final", {**BOTH, "effect_items": True, "goal_mode": "one_final", "h2_skullsanity": "non_scoring"}),
    ("ce_h2/finals_early", {**BOTH, "ce_final_mission": "keyes", "h2_final_mission": "regret"}),
]


def capture():
    cases = {f"{name}/{seed}": {"options": options, "seed": seed, "snap": snapshot(options, seed)}
             for name, options in CASES for seed in SEEDS}
    return {"cases": cases, "datapackage": {"items": MCCWorld.item_name_to_id, "locations": MCCWorld.location_name_to_id}}


if __name__ == "__main__":
    import contextlib
    import io
    import pathlib
    import sys
    with contextlib.redirect_stdout(io.StringIO()):
        data = {"source_commit": sys.argv[1], **capture()}
    pathlib.Path(sys.argv[2]).write_bytes(golden_json(data).encode("utf-8"))
