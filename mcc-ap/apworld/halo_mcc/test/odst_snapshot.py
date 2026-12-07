"""Golden cases for ODST seeds (8.REACH.A): ODST-only, CE+ODST, all four games, captured from the code BEFORE Reach support so adding
the Reach registry row can be proven not to reorder the pool, locations, logic, RNG or fill of a seed that does not use Reach.
Same snapshot as ce_snapshot (it includes the whole slot_data). Capture, from the Archipelago worktree:
    cd .toolchain/ap-run; python -m worlds.halo_mcc.test.odst_snapshot <source note> <odst_golden.json>
(Only re-capture after an Archipelago upgrade, or with code whose ODST output is already known to be right.)"""
from .ce_snapshot import golden_json, snapshot, MCCWorld

ODST_ONLY = {"ce_enabled": False, "odst_enabled": True}
CE_ODST = {"ce_enabled": True, "odst_enabled": True}
ALL4 = {"ce_enabled": True, "h2_enabled": True, "h3_enabled": True, "odst_enabled": True}
SEEDS = [1, 2, 3]
EXTRAS = {"odst_beacon_checks": True, "odst_audio_log_checks": True}


def _matrix():
    cases = []
    for gname, games in (("odst", ODST_ONLY), ("ce_odst", CE_ODST), ("all4", ALL4)):
        for goal in ("per_game", "one_final"):
            for finals in ("fixed", "random"):
                opts = {**games, "goal_mode": goal}
                if finals == "random":
                    for g in ("ce", "h2", "h3", "odst"):
                        if games.get(f"{g}_enabled"):
                            opts[f"{g}_final_mission"] = "random_choice"
                cases.append((f"{gname}/{goal}/{finals}", opts))
    return cases


CASES = _matrix() + [
    ("odst/extras", {**ODST_ONLY, **EXTRAS}),
    ("all4/skulls_effects_deathlink", {**ALL4, **EXTRAS, "skullsanity": "all", "h2_skullsanity": "all", "effect_items": True,
                                       "death_link": True, "death_link_amnesty": 3}),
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
