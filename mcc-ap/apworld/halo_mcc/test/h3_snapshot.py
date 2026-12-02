"""Golden cases for Halo 3 seeds (8.ODST.A): H3-only, CE+H3, CE+H2+H3, captured from the code BEFORE ODST support so adding the
ODST registry row can be proven not to reorder the pool, locations, logic, RNG or fill of a seed that does not use ODST.
Same snapshot as ce_snapshot (it includes the whole slot_data). Capture, from the Archipelago worktree:
    cd .toolchain/ap-run; python -m worlds.halo_mcc.test.h3_snapshot <source note> <h3_golden.json>
(Only re-capture after an Archipelago upgrade, or with code whose H3 output is already known to be right.)"""
from .ce_snapshot import golden_json, snapshot, MCCWorld

H3_ONLY = {"ce_enabled": False, "h3_enabled": True}
CE_H3 = {"ce_enabled": True, "h3_enabled": True}
ALL3 = {"ce_enabled": True, "h2_enabled": True, "h3_enabled": True}
SEEDS = [1, 2, 3, 4, 5, 123456]


def _matrix():
    cases = []
    for gname, games in (("h3", H3_ONLY), ("ce_h3", CE_H3), ("all3", ALL3)):
        for goal in ("per_game", "one_final"):
            for finals in ("fixed", "random"):
                opts = {**games, "goal_mode": goal}
                if finals == "random":
                    opts["h3_final_mission"] = "random_choice"
                    if games.get("ce_enabled"):
                        opts["ce_final_mission"] = "random_choice"
                    if games.get("h2_enabled"):
                        opts["h2_final_mission"] = "random_choice"
                cases.append((f"{gname}/{goal}/{finals}", opts))
    return cases


CASES = _matrix() + [
    ("h3/early_final", {**H3_ONLY, "h3_final_mission": "crows_nest"}),
    ("ce_h3/skulls_kills", {**CE_H3, "skullsanity": "all", "kill_milestone_interval": 25, "effect_items": True}),
    ("all3/skulls_effects", {**ALL3, "skullsanity": "all", "h2_skullsanity": "all", "effect_items": True,
                             "goal_mode": "one_final"}),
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
